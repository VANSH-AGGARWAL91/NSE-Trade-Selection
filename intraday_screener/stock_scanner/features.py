"""The one place where scoring features are built. Live scan and backtest both call cross_section()."""
import numpy as np
import pandas as pd

from ..scoring.model import REQUIRED, signed_pct

MAX_GAP_ATR = 6     # larger than this is more likely a corporate action or bad data than a tradable gap


def index_move(mins, o, c, decision: int) -> float | None:
    """Index return from the open to the decision time, in %."""
    k, s = np.searchsorted(mins, decision), np.searchsorted(mins, 555)
    if k <= s or mins[k - 1] < decision - 3:
        return None
    return float(100 * (c[k - 1] / o[s] - 1))


def cross_section(prev: pd.DataFrame, snap: pd.DataFrame, nifty_move: float, nifty_atr_pct: float) -> pd.DataFrame:
    """prev: eligible stocks indexed by isin, values as of the previous session (needs close, atr, atr_pct,
    range_forecast, daily_trend, beta, sector, traded_value_cr). snap: today's snapshots plus avg_cum_volume."""
    d = prev.join(snap, how="inner")
    if d.empty:
        return d.assign(**{c: pd.Series(dtype=float) for c in REQUIRED if c not in d})
    d = d.copy()
    d["rvol"] = d["cum_volume"] / d["avg_cum_volume"]
    d["gap_atr"] = (d["open"] - d["close"]) / d["atr"]
    d["or_range_atr"] = (d["or_high"] - d["or_low"]) / d["atr"]
    d["open_return_atr"] = (d["last"] - d["open"]) / d["atr"]
    d["vwap_dist_atr"] = (d["last"] - d["vwap"]) / d["atr"]
    d["expansion"] = (d["gap_atr"].abs() + d["or_range_atr"]) / 2
    d = d[(d["gap_atr"].abs() <= MAX_GAP_ATR) & np.isfinite(d["rvol"])].copy()
    if d.empty:
        return d.assign(opening_drive=0.0, residual_strength=0.0, alignment=0.0)
    d["opening_drive"] = (signed_pct(d["open_return_atr"]) + signed_pct(d["vwap_dist_atr"]) + d["or_position"]) / 3
    move = 100 * (d["last"] / d["open"] - 1)
    resid = move - d["beta"] * nifty_move
    above = (d["last"] > d["vwap"]).astype(float)
    breadth = 2 * above.mean() - 1
    known = d["sector"] != "Unclassified"
    size = d.groupby("sector")["sector"].transform("size").where(known, 0)
    usable = size >= 4
    loo = lambda s: (s.groupby(d["sector"]).transform("sum") - s) / (size - 1).clip(lower=1)
    sector_resid = loo(resid).where(usable, 0.0)
    sector_breadth = (2 * loo(above) - 1).where(usable, breadth)
    d["sector_move"] = loo(move).where(usable)
    d["residual_strength"] = (resid - sector_resid) / d["atr_pct"]
    d["alignment"] = (np.tanh(4 * nifty_move / nifty_atr_pct) + breadth + sector_breadth) / 3
    d["breadth"], d["nifty_move"] = breadth, nifty_move
    return d.dropna(subset=REQUIRED)
