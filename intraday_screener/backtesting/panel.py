"""Builds the research panel: one row per stock, day and decision time, with features and later outcomes."""
import logging
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from ..data.store import Store
from ..data.universe import eligible_mask, load_reference
from ..indicators.daily import daily_features
from ..indicators.intraday import minutes, snapshot
from ..market_analysis.regime import regime_table
from ..stock_scanner.features import cross_section, index_move
from .outcomes import outcome

log = logging.getLogger("panel")
NIFTY, NIFTY500, BANK, VIX = (f"NSE_INDEX|{n}" for n in ("Nifty 50", "Nifty 500", "Nifty Bank", "India VIX"))


def daily_table(store: Store, ref: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """Daily features for every stock, with rolling beta. Row D is known only after the close of D."""
    mkt = store.load(NIFTY500, "daily")
    m = pd.Series(mkt["close"].pct_change().values, index=mkt["ts"])
    n, parts = cfg["features"]["beta_days"], []
    for r in ref.itertuples():
        d = store.load(r.key, "daily")
        if len(d) < cfg["universe"]["min_history_sessions"]:
            continue
        f = daily_features(d)
        x = m.reindex(d["ts"]).to_numpy()
        ret, x = f["ret"], pd.Series(x, index=f.index)
        f["beta"] = (ret.rolling(n, min_periods=40).cov(x) / x.rolling(n, min_periods=40).var()).clip(0, 3)
        f["resid"] = ret - f["beta"].shift() * x
        f.insert(0, "isin", r.isin)
        parts.append(f)
    out = pd.concat(parts, ignore_index=True)
    out["date"] = out["ts"].dt.date
    return out


def eligibility(daily: pd.DataFrame, u: dict, calendar) -> pd.DataFrame:
    """(isin, date) rows where the stock may be considered on `date`, using the previous session's values."""
    nxt = dict(zip(calendar[:-1], calendar[1:]))
    e = daily[eligible_mask(daily, u)].copy()
    e["prev_date"], e["date"] = e["date"], e["date"].map(nxt)
    return e.dropna(subset=["date"])


def wanted_minutes(elig: pd.DataFrame, ref: pd.DataFrame, start: str) -> dict[str, set[str]]:
    """Months to download per stock: each eligible month plus the one before it, for the volume average."""
    key = dict(zip(ref["isin"], ref["key"]))
    month = pd.to_datetime(elig["date"]).dt.to_period("M")
    want: dict[str, set[str]] = {}
    for isin, m in set(zip(elig["isin"], month)):
        for p in (m, m - 1):
            if p >= pd.Period(start, "M"):
                want.setdefault(str(p), set()).add(key[isin])
    return want


def _days(df: pd.DataFrame):
    local = df["ts"].dt.tz_localize(None)
    mins = (local.dt.hour * 60 + local.dt.minute).to_numpy()
    day = local.dt.normalize().to_numpy()
    cuts = np.flatnonzero(np.r_[True, day[1:] != day[:-1]]) if len(day) else []
    arr = [df[c].to_numpy(float) for c in ("open", "high", "low", "close", "volume")]
    for a, b in zip(cuts, np.r_[cuts[1:], len(day)].astype(int) if len(day) else []):
        yield pd.Timestamp(day[a]).date(), mins[a:b], *(x[a:b] for x in arr)


def stock_days(root: str, key: str, isin: str, atr: dict, calendar: list, decisions: list[int], end: int, rvol_days: int,
               tgt: float, stop: float, holdout) -> pd.DataFrame | None:
    store = Store.__new__(Store)
    store.root = Path(root)
    files = sorted(p.parent.name for p in (store.root / "1min").glob(f"*/{store.path(key, '1min', 'x').name}"))
    if not files:
        return None
    df = pd.concat([store.load(key, "1min", f) for f in files], ignore_index=True)
    if df.empty:
        return None
    rows = []
    for day, mins, o, h, l, c, v in _days(df):
        for t in decisions:
            s = snapshot(mins, o, h, l, c, v, t)
            if s is None:
                continue
            res = outcome(mins, o, h, l, c, t, end, atr[day], tgt, stop) if day in atr and day < holdout else None
            rows.append({"isin": isin, "date": day, "decision": t, **s, **(res or {})})
    if not rows:
        return None
    out = pd.DataFrame(rows)
    parts = []
    for t, g in out.groupby("decision"):
        vol = g.set_index("date")["cum_volume"].reindex(calendar)
        avg = vol.shift().rolling(rvol_days, min_periods=max(1, int(rvol_days * .7))).mean()
        parts.append(g.assign(avg_cum_volume=g["date"].map(avg)))
    return pd.concat(parts, ignore_index=True)


def build(store: Store, cfg: dict, open_holdout=False, workers=8) -> pd.DataFrame:
    ref = load_reference(store)
    daily = daily_table(store, ref, cfg)
    nifty_d = store.load(NIFTY, "daily")
    calendar = sorted(nifty_d["ts"].dt.date)
    elig = eligibility(daily, cfg["universe"], calendar)
    regimes = regime_table(nifty_d, store.load(BANK, "daily"), store.load(VIX, "daily"))
    s = cfg["session"]
    decisions = sorted({minutes(s["decision"]), *map(minutes, s["alternatives"])})
    holdout = pd.Timestamp("2100-01-01" if open_holdout else cfg["backtest"]["holdout_start"]).date()

    index_months = sorted(p.parent.name for p in (store.root / "1min").glob(f"*/{store.path(NIFTY, '1min', 'x').name}"))
    idx = pd.concat([store.load(NIFTY, "1min", m) for m in index_months], ignore_index=True)
    moves = {(d, t): index_move(mins, o, c, t) for d, mins, o, _, _, c, _ in _days(idx)
             if ((mins >= 555) & (mins < 910)).sum() >= 340 for t in decisions}      # full sessions only

    atr = {k: dict(zip(g["date"], g["atr"])) for k, g in elig.groupby("isin")}
    key = dict(zip(ref["isin"], ref["key"]))
    args = [(str(store.root), key[i], i, atr[i], calendar, decisions, minutes(s["outcome_end"]), cfg["features"]["rvol_days"],
             cfg["outcome"]["target_atr"], cfg["outcome"]["stop_atr"], holdout) for i in atr]
    with ProcessPoolExecutor(workers) as pool:
        snaps = [x for x in pool.map(stock_days, *zip(*args), chunksize=4) if x is not None]
    snaps = pd.concat(snaps, ignore_index=True)
    log.info("%d stock-day snapshots", len(snaps))

    elig = elig.merge(ref[["isin", "symbol", "sector"]], on="isin").set_index("isin")
    by_day = dict(tuple(elig.groupby("date")))
    out = []
    for (day, t), snap in snaps.groupby(["date", "decision"]):
        move = moves.get((day, t))
        if day not in by_day or move is None:
            continue
        prev = by_day[day]
        reg = regimes.loc[prev["prev_date"].iloc[0]]
        x = cross_section(prev.drop(columns=["date", "ts", "open"], errors="ignore"),
                          snap.drop(columns=["date"]).set_index("isin"), move, reg["nifty_atr_pct"])
        if len(x) >= 20:
            out.append(x.assign(date=day, trend=int(reg["trend"]), high_vol=bool(reg["high_vol"])))
    panel = pd.concat(out).reset_index(names="isin")
    panel.to_parquet(store.root / "panel.parquet")
    daily.pivot(index="date", columns="isin", values="resid").to_parquet(store.root / "resid.parquet")
    return panel
