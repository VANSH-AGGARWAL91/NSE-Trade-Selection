"""Applies selectors day by day, then measures the picks against the same day's eligible stocks."""
import numpy as np
import pandas as pd

from ..scoring import model
from ..scoring.selection import pick, quality_floor


class Correlations:
    """60-day correlation of market-adjusted returns, using sessions before the decision day only."""

    def __init__(self, resid: pd.DataFrame, days=60):
        self.r, self.days = resid.sort_index(), days
        self.index = np.array(self.r.index)

    def on(self, day):
        k = np.searchsorted(self.index, day)
        window = self.r.iloc[max(0, k - self.days):k]

        def corr(a, b):
            if a not in window or b not in window:
                return None
            pair = window[[a, b]].dropna()
            return float(pair[a].corr(pair[b])) if len(pair) >= 40 else None
        return corr


def score_panel(p: pd.DataFrame, name: str, cfg: dict, weights=None) -> pd.DataFrame:
    rng = np.random.default_rng(cfg["backtest"]["seed"])
    fn = {"two_part": lambda d: model.two_part(d, weights or cfg["score"]), "eight_factor": model.eight_factor}.get(
        name, lambda d: model.baseline(d, name, rng))
    return p.join(pd.concat([fn(g) for _, g in p.groupby("date", sort=True)]))


def select(scored: pd.DataFrame, cfg: dict, corrs: Correlations | None, min_score=None, trend_rule=False) -> pd.DataFrame:
    s, picks = cfg["selection"], []
    for day, g in scored.groupby("date", sort=True):
        trend = int(g["trend"].iloc[0]) if trend_rule else 0
        if "movement" in g:
            g = quality_floor(g, s)
        chosen, _ = pick(g, s["max_picks"], min_score, corrs.on(day) if corrs else None, s["max_correlation"],
                         trend, s["counter_trend_extra_direction"])
        picks.append(chosen.assign(rank=range(1, len(chosen) + 1)))
    return attach_results(pd.concat(picks), scored)


def attach_results(picks: pd.DataFrame, universe: pd.DataFrame) -> pd.DataFrame:
    p = picks.dropna(subset=["clean_long"]).copy()
    day = universe.groupby("date").agg(cl=("clean_long", "mean"), cs=("clean_short", "mean"), rng=("range_atr", "mean"),
                                       up=("move_atr", lambda x: (x > 0).mean()), rp=("range_pct", "mean")) \
        if "range_pct" in universe else None
    long = p["side"] > 0
    p["clean"] = np.where(long, p["clean_long"], p["clean_short"])
    p["signed_move_atr"], p["signed_move_pct"] = p["side"] * p["move_atr"], p["side"] * p["move_pct"]
    p["right_way"] = (p["signed_move_atr"] > 0).astype(float)
    p["mfe_atr"], p["mae_atr"] = np.where(long, p["up_atr"], p["down_atr"]), np.where(long, p["down_atr"], p["up_atr"])
    if day is not None:
        j = p[["date"]].join(day, on="date")
        p["clean_random"] = (j["cl"] + j["cs"]) / 2                       # random stock, random side
        p["clean_same_side"] = np.where(long, j["cl"], j["cs"])           # random stock, our side
        p["way_same_side"] = np.where(long, j["up"], 1 - j["up"])
        p["range_day"], p["range_pct_day"] = j["rng"], j["rp"]
    return p


def by_day_ci(p: pd.DataFrame, col, base=None, n=2000, seed=7) -> tuple[float, float, float]:
    """Mean and 95% interval, resampling whole days. `base` is a column or number to subtract."""
    x = p[col] - (p[base] if isinstance(base, str) else (base or 0))
    g = x.groupby(p["date"]).agg(["sum", "count"]).to_numpy(float)
    if not len(g):
        return (np.nan,) * 3
    i = np.random.default_rng(seed).integers(0, len(g), (n, len(g)))
    boot = g[i, 0].sum(1) / g[i, 1].sum(1)
    return float(x.mean()), *map(float, np.percentile(boot, [2.5, 97.5]))


def summary(p: pd.DataFrame, cost_pct: float, n=2000) -> dict:
    ci = lambda c, b=None: by_day_ci(p, c, b, n)
    return {"days": int(p["date"].nunique()), "picks": len(p), "clean": ci("clean"), "clean_vs_random": ci("clean", "clean_random"),
            "clean_vs_same_side": ci("clean", "clean_same_side"), "right_way": ci("right_way"),
            "right_way_vs_half": ci("right_way", 0.5), "range_ratio_vs_day": ci("range_atr", "range_day"),
            "range_pct_vs_day": ci("range_pct", "range_pct_day"), "range_pct": float(p["range_pct"].mean()),
            "mfe_atr": float(p["mfe_atr"].mean()), "mae_atr": float(p["mae_atr"].mean()),
            "gross_move_pct": ci("signed_move_pct"), "net_move_pct": ci("signed_move_pct", cost_pct),
            "realised_vol_pct": float(p["realised_vol_pct"].mean())}
