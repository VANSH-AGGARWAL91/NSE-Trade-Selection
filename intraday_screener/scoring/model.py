"""Scores. Input: one row per eligible stock for ONE day and ONE decision time."""
import numpy as np
import pandas as pd

REQUIRED = ["rvol", "range_forecast", "expansion", "opening_drive", "residual_strength", "alignment", "daily_trend"]


def pct(s: pd.Series) -> pd.Series:
    """Percentile in (0, 1) among today's eligible stocks."""
    return (s.rank() - 0.5) / s.notna().sum()


def signed_pct(s: pd.Series) -> pd.Series:
    """Keeps the sign: rank by size, then restore direction. Zero stays neutral."""
    return np.sign(s) * pct(s.abs())


def two_part(day: pd.DataFrame, w: dict) -> pd.DataFrame:
    m, d = w["movement"], w["direction"]
    out = pd.DataFrame(index=day.index)
    out["movement"] = sum(m[f] * pct(day[f]) for f in m) / sum(m.values())
    out["direction"] = (d["opening_drive"] * signed_pct(day["opening_drive"])
                        + d["residual_strength"] * signed_pct(day["residual_strength"])
                        + d["alignment"] * day["alignment"].clip(-1, 1)
                        + d["daily_trend"] * day["daily_trend"].clip(-1, 1)) / sum(d.values())
    out["score"] = 100 * np.sqrt(out["movement"] * out["direction"].abs())
    out["side"] = np.sign(out["direction"])
    return out


def eight_factor(day: pd.DataFrame) -> pd.DataFrame:
    """The weights proposed in the original brief. News (10%) has no history, so the other 90% is rescaled."""
    side = np.sign(day["open_return_atr"]).replace(0, 1)
    along = lambda s: pct(s * side)
    f = (.20 * (along(day["open_return_atr"]) + along(day["daily_trend"])) / 2 + .15 * along(day["residual_strength"])
         + .15 * (pct(day["rvol"]) + pct(day["traded_value_cr"])) / 2 + .15 * along(day["vwap_dist_atr"])
         + .10 * pct(day["atr_pct"]) + .10 * along(day["alignment"])
         + .05 * along(np.sign(day["open_return_atr"]) + np.sign(day["daily_trend"]))) / .90
    return pd.DataFrame({"score": 100 * f, "side": side}, index=day.index)


def baseline(day: pd.DataFrame, name: str, rng=None) -> pd.DataFrame:
    side = np.sign(day["open_return_atr"]).replace(0, 1)
    score = {"top_rvol": lambda: day["rvol"], "top_gap": lambda: day["gap_atr"].abs(),
             "top_open_return": lambda: day["open_return_atr"].abs(),
             "random": lambda: pd.Series(rng.random(len(day)), index=day.index)}[name]()
    if name == "top_gap":
        side = np.sign(day["gap_atr"]).replace(0, 1)
    if name == "random":
        side = pd.Series(rng.choice([-1, 1], len(day)), index=day.index)
    return pd.DataFrame({"score": score, "side": side}, index=day.index)
