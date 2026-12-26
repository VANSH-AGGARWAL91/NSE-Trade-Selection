"""Walk-forward validation. Anything fitted uses only days before the test quarter."""
import json
import logging
from contextlib import closing

import numpy as np
import pandas as pd
from scipy.stats import kurtosis, norm, skew

from ..data.store import now
from ..indicators.intraday import minutes
from . import ml
from .costs import round_trip_pct
from .evaluate import Correlations, attach_results, by_day_ci, score_panel, select, summary

log = logging.getLogger("walkforward")
MOVE = ["rvol", "range_forecast", "expansion", "atr_pct", "adx", "bandwidth"]
SIDE = ["opening_drive", "residual_strength", "alignment", "daily_trend", "gap_atr", "open_return_atr", "vwap_dist_atr",
        "or_position", "rsi", "macd_hist_atr", "roc10", "cmf", "obv_slope"]


def feature_tests(p: pd.DataFrame) -> list[dict]:
    """Daily rank correlation of each feature with the later range (movement) or later move (direction)."""
    rows = []
    for kind, cols, target in (("movement", MOVE, "range_pct"), ("direction", SIDE, "move_atr")):
        ranks = p.groupby("date")[[*cols, target]].rank()
        for c in cols:
            ic = pd.concat([ranks[[c, target]], p["date"]], axis=1).dropna().groupby("date")[[c, target]] \
                .apply(lambda g: g[c].corr(g[target]) if len(g) > 10 else np.nan).dropna()
            rows.append({"feature": c, "predicts": kind, "ic": float(ic.mean()),
                         "t": float(ic.mean() / ic.std() * np.sqrt(len(ic))) if ic.std() > 0 else 0.0, "days": len(ic)})
    return rows


def quarters(cfg):
    a, b = pd.Timestamp(cfg["backtest"]["first_test"]), pd.Timestamp(cfg["backtest"]["holdout_start"])
    q = pd.date_range(a, b, freq="QS")
    return [(x.date(), y.date()) for x, y in zip(q[:-1], q[1:])]


def find_gate(train: pd.DataFrame, cost: float, min_days=60) -> float | None:
    """Lowest score at which training picks moved further the chosen way than costs. None if no level did."""
    for s in np.quantile(train["score"], np.linspace(0, .8, 17)):
        g = train[train["score"] >= s]
        if g["date"].nunique() >= min_days and by_day_ci(g, "signed_move_pct", cost, 500)[1] > 0:
            return float(s)
    return None


def deflated_sharpe(daily: np.ndarray, sharpes: list[float]) -> float:
    """Probability that the true Sharpe is above what the best of N lucky trials would show."""
    n, sr = len(daily), daily.mean() / daily.std(ddof=1)
    k, spread = max(2, len(sharpes)), np.std(sharpes, ddof=1) if len(sharpes) > 1 else 0
    g = 0.5772156649
    best = spread * ((1 - g) * norm.ppf(1 - 1 / k) + g * norm.ppf(1 - 1 / (k * np.e)))
    denom = np.sqrt(max(1e-9, 1 - skew(daily) * sr + (kurtosis(daily, fisher=False) - 1) / 4 * sr ** 2))
    return float(norm.cdf((sr - best) * np.sqrt(n - 1) / denom))


def daily_net(p, cost):
    return (p["signed_move_pct"] - cost).groupby(p["date"]).mean()


def verdict(two: dict, base: dict[str, dict]) -> dict:
    moves = two["range_ratio_vs_day"][1] > 0 and two["range_pct_vs_day"][1] > 0
    way = (two["clean_vs_same_side"][1] > 0 and two["right_way_vs_half"][1] > 0
           and all(two["clean"][0] > b["clean"][0] for b in base.values()))
    text = {(True, True): "Movement and direction both beat the baselines",
            (True, False): "Finds stocks that move. Direction is UNPROVEN",
            (False, True): "Direction beat the baselines but movement did not. Treat as unproven",
            (False, False): "NOT WORKING: neither movement nor direction beat the baselines"}[(moves, way)]
    return {"movement_passes": bool(moves), "direction_passes": bool(way), "text": text}


def run(store, cfg, with_ml=True) -> dict:
    full = pd.read_parquet(store.root / "panel.parquet")
    lock = pd.Timestamp(cfg["backtest"]["holdout_start"]).date()
    full = full[(full["date"] < lock)].dropna(subset=["clean_long"])
    corrs = Correlations(pd.read_parquet(store.root / "resid.parquet"), cfg["features"]["corr_days"])
    cost, n = round_trip_pct(cfg["costs"]), cfg["backtest"]["bootstrap"]
    main_t, qs = minutes(cfg["session"]["decision"]), quarters(cfg)
    first = qs[0][0]
    p = full[full["decision"] == main_t].reset_index(drop=True)
    qs = [q for q in qs if ((p["date"] >= q[0]) & (p["date"] < q[1])).any()]
    if not qs or not (p["date"] < first).any():
        raise SystemExit("Not enough stored history yet: finish download-minutes, then run panel again.")
    test = p[p["date"] >= first]
    picks, results = {}, {}
    for name in ["two_part", "eight_factor", "top_rvol", "top_gap", "top_open_return", "random"]:
        scored = score_panel(p, name, cfg)
        chosen = select(scored, cfg, corrs if name in ("two_part", "eight_factor") else None)
        picks[name] = chosen[chosen["date"] >= first]
        results[name] = summary(picks[name], cost, n)
        if name == "two_part":
            train_all, two_scored = chosen, scored
        log.info("%s clean=%.3f", name, results[name]["clean"][0])
    # Same rules at other decision times
    for t in map(minutes, cfg["session"]["alternatives"]):
        alt = score_panel(full[full["decision"] == t].reset_index(drop=True), "two_part", cfg)
        name = f"two_part_{t // 60:02d}{t % 60:02d}"
        picks[name] = select(alt, cfg, corrs).query("date >= @first")
        results[name] = summary(picks[name], cost, n)
    # The minimum score, learned before each quarter
    gates, gated = [], []
    for a, b in qs:
        gate = find_gate(train_all[train_all["date"] < a], cost)
        gates.append({"quarter": str(a), "min_score": gate})
        if gate is not None:
            gated.append(select(two_scored[(two_scored["date"] >= a) & (two_scored["date"] < b)], cfg, corrs, gate, True))
    if gated and sum(map(len, gated)):
        picks["two_part_gated"] = pd.concat(gated)
        results["two_part_gated"] = summary(picks["two_part_gated"], cost, n)
    importance = None
    if with_ml:
        for name in ("logistic", "xgboost"):
            out = []
            for a, b in qs:
                scored, model = ml.fit_score(name, p[p["date"] < a], p[(p["date"] >= a) & (p["date"] < b)], cfg["backtest"]["seed"])
                out.append(select(scored, cfg, corrs))
            picks[name] = pd.concat(out)
            results[name] = summary(picks[name], cost, n)
            log.info("%s clean=%.3f", name, results[name]["clean"][0])
            if name == "xgboost":
                importance = dict(sorted(zip(ml.SIZE + ml.SIGNED, map(float, model.feature_importances_)), key=lambda x: -x[1]))
    two = picks["two_part"]
    q_of = lambda d: pd.PeriodIndex(pd.to_datetime(d["date"]), freq="Q").astype(str)
    per_q = {k: v.groupby(q_of(v))["clean"].mean() for k, v in picks.items()}
    ml_wins = {k: int((per_q[k] > per_q["two_part"]).sum()) for k in ("logistic", "xgboost") if k in per_q}
    sharpes = [float(x.mean() / x.std()) for x in (daily_net(v, cost) for v in picks.values()) if len(x) > 20 and x.std() > 0]
    base = {k: results[k] for k in ("random", "top_rvol", "top_gap", "top_open_return")}
    report = {
        "created_at": now(), "period": [str(test["date"].min()), str(test["date"].max())], "holdout": "2026 not opened",
        "quarters": len(qs), "eligible_per_day": float(test.groupby("date").size().median()), "cost_pct": cost,
        "cost_pct_50k": round_trip_pct(cfg["costs"], 50000), "cost_pct_double_slippage": round_trip_pct(cfg["costs"], None, 2),
        "results": results, "gates": gates, "features": feature_tests(p[p["date"] >= first]),
        "by_rank": {int(r): summary(g, cost, n) for r, g in two.groupby("rank")},
        "by_regime": {f"trend {t:+d}, {'high' if h else 'normal'} vol": {"picks": len(g), "clean": by_day_ci(g, "clean", None, n),
                      "vs_random": by_day_ci(g, "clean", "clean_random", n)} for (t, h), g in two.groupby(["trend", "high_vol"])},
        "by_quarter": {k: v.round(4).to_dict() for k, v in per_q.items()}, "ml_quarters_won": ml_wins, "importance": importance,
        "trials": len(picks), "deflated_sharpe_two_part": deflated_sharpe(daily_net(two, cost).to_numpy(), sharpes),
        "verdict": verdict(results["two_part"], base)}
    (store.root / "results.json").write_text(json.dumps(report, indent=1, default=str), encoding="utf-8")
    pd.concat([v.assign(model=k) for k, v in picks.items()]).to_parquet(store.root / "backtest_picks.parquet")
    with closing(store.db()) as db, db:
        db.executemany("INSERT INTO trials(created_at,name,params,metric) VALUES(?,?,?,?)",
                       [(now(), k, json.dumps(cfg["score"]), r["clean"][0]) for k, r in results.items()])
    return report


def cost_lines(r: dict) -> list[str]:
    """What the main method keeps after costs, under the planned cost and two harsher ones."""
    mean, low, high = r["results"]["two_part"]["net_move_pct"]
    out = []
    for label, key in (("planned position size", "cost_pct"), ("Rs 50,000 per stock", "cost_pct_50k"), ("double slippage", "cost_pct_double_slippage")):
        extra = r[key] - r["cost_pct"]
        sign = "above zero" if low - extra > 0 else "below zero" if high - extra < 0 else "not distinguishable from zero"
        out.append(f"After costs, {label} ({r[key]:.3f}%): {mean - extra:+.3f}% per pick ({low - extra:+.3f} to {high - extra:+.3f}), {sign}")
    return out


def text(r: dict) -> str:
    f = lambda x, s=100, u="%": f"{s * x[0]:.1f}{u} ({s * x[1]:.1f} to {s * x[2]:.1f})"
    out = [f"Verdict: {r['verdict']['text']}", f"Test period {r['period'][0]} to {r['period'][1]}, {r['holdout']}. "
           f"Median eligible stocks per day {r['eligible_per_day']:.0f}. Cost per round trip {r['cost_pct']:.3f}%.", "",
           "| Method | Picks | Clean Move Rate | Against random | Right direction | Range % (vs day) | Net move % |", "|---|---|---|---|---|---|---|"]
    for k, x in r["results"].items():
        out.append(f"| {k} | {x['picks']} | {f(x['clean'])} | {f(x['clean_vs_random'], 100, ' pts')} | {f(x['right_way'])} | "
                   f"{x['range_pct']:.2f} (+{x['range_pct_vs_day'][0]:.2f}) | {f(x['net_move_pct'], 1, '')} |")
    return "\n".join(out + [""] + cost_lines(r))
