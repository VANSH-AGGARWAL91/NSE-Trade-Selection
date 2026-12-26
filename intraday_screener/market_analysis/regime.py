"""Market state, using daily data up to the previous session."""
from pathlib import Path

import numpy as np
import pandas as pd

from ..indicators.daily import daily_features

EVENTS = Path(__file__).parents[1] / "config" / "events.csv"


def regime_table(nifty: pd.DataFrame, bank: pd.DataFrame, vix: pd.DataFrame) -> pd.DataFrame:
    """Indexed by session date; row D is what was known after the close of D."""
    f = lambda d: daily_features(d.assign(volume=1.0)).assign(date=d["ts"].dt.date).set_index("date")
    n, b = f(nifty), f(bank)
    v = vix.assign(date=vix["ts"].dt.date).set_index("date")["close"]
    out = pd.DataFrame({"nifty_trend": n["daily_trend"], "bank_trend": b["daily_trend"], "nifty_atr_pct": n["atr_pct"],
                        "nifty_close": n["close"]})
    out["vix"] = v.reindex(out.index)
    out["vix_pct"] = v.rolling(250, min_periods=60).rank(pct=True).reindex(out.index)
    t = (out["nifty_trend"] + out["bank_trend"]) / 2
    out["trend"] = np.select([t > 0.25, t < -0.25], [1, -1], 0)
    out["high_vol"] = out["vix_pct"] > 0.8
    out["low_vol"] = out["vix_pct"] < 0.2
    return out


def events() -> dict[str, str]:
    e = pd.read_csv(EVENTS)
    return dict(zip(e["date"], e["event"]))


def label(row, day=None) -> str:
    """The six names from the brief, most important first."""
    if day is not None and str(day) in events():
        return f"Event-driven ({events()[str(day)]})"
    trend = {1: "Strong bullish", -1: "Strong bearish", 0: "Sideways"}[int(row["trend"])]
    return trend + (", high-volatility" if row["high_vol"] else ", low-volatility" if row["low_vol"] else "")
