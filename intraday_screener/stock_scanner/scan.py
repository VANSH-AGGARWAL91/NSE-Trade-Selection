"""Daily scan: the same features and rules as the backtest, plus live-only checks (spread, circuit, freshness)."""
import json
import logging
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

import numpy as np
import pandas as pd

from ..backtesting import panel as P
from ..backtesting.evaluate import Correlations
from ..data import universe as U
from ..data.provider import ProviderError
from ..data.store import now
from ..indicators.intraday import minutes, snapshot
from ..market_analysis import regime as R
from ..scoring import model
from ..scoring.selection import pick, quality_floor
from .features import cross_section, index_move

log = logging.getLogger("scan")


class DataProblem(RuntimeError):
    pass


def _today(df, day):
    return next((x for x in P._days(df) if x[0] == day), None) if len(df) else None


def _average_volume(store, key, day, decision, calendar, n):
    past = [d for d in calendar if d < day][-n:]
    months = sorted({f"{d:%Y-%m}" for d in past})
    df = [x for x in (store.load(key, "1min", m) for m in months) if len(x)]
    if not df:
        return np.nan
    vols = [s["cum_volume"] for d, *a in P._days(pd.concat(df, ignore_index=True)) if d in past and (s := snapshot(*a, decision))]
    return float(np.mean(vols)) if len(vols) >= max(1, int(n * .7)) else np.nan


def validation(store) -> dict:
    path = store.root / "results.json"
    if not path.exists():
        return {"text": "NOT YET BACKTESTED", "movement_passes": False, "direction_passes": False, "gate": None}
    r = json.loads(path.read_text(encoding="utf-8"))
    return {**r["verdict"], "gate": r["gates"][-1]["min_score"] if r["verdict"]["direction_passes"] else None}


def spread_checks(quotes: pd.DataFrame, cfg: dict, at: pd.Timestamp) -> pd.DataFrame:
    q = quotes.set_index("key")
    mid = (q["bid"] + q["ask"]) / 2
    q["spread_pct"] = 100 * (q["ask"] - q["bid"]) / mid
    band = 100 * (q["upper_circuit"] - q["lower_circuit"]) / (q["upper_circuit"] + q["lower_circuit"])
    age = (at - pd.to_datetime(q["quote_time"], utc=True).dt.tz_convert("Asia/Kolkata")).dt.total_seconds()
    why = pd.Series("", index=q.index)
    why[band <= cfg["universe"]["min_price_band_pct"] - .5] = "price band too tight"
    why[q["spread_pct"] > cfg["universe"]["max_spread_pct"]] = "bid-ask spread too wide"
    why[q["spread_pct"].isna()] = "no two-sided quote"
    why[(age > cfg["data"]["max_staleness_seconds"]) | age.isna()] = "stale quote"
    q["blocked"], q["age_seconds"] = why, age
    return q


def run(cfg, store, provider, decision: str, day=None) -> dict:
    """day=None scans live. A past date replays stored candles: selection only, and nothing is saved to history."""
    replay, at = day is not None, pd.Timestamp.now(tz="Asia/Kolkata")
    day, t, warn = day or at.date(), minutes(decision), []
    ref = U.load_reference(store)
    nifty_d = store.load(P.NIFTY, "daily")
    calendar = sorted(nifty_d["ts"].dt.date)
    past = [d for d in calendar if d < day]
    if not past:
        raise DataProblem("No daily history before this date. Run: prepare")
    last = past[-1]
    if not replay:
        if at.hour * 60 + at.minute < t:
            raise DataProblem(f"It is before {decision} IST. The scan needs completed candles up to that time.")
        if at.hour * 60 + at.minute >= 930:
            raise DataProblem("The market closed at 15:30, so there is nothing to select today. Run the scan after 09:30 on the next trading day.")
        gap = len(pd.bdate_range(last, day)) - 2
        if gap >= 3:
            raise DataProblem(f"Daily data stops at {last}. Run: prepare")
        if gap >= 1:
            warn.append(f"Latest daily data is {last}. Fine if there was a holiday since, otherwise run prepare.")
    load = (lambda key: store.load(key, "1min", f"{day:%Y-%m}")) if replay else provider.today_candles
    idx = _today(load(P.NIFTY), day)
    move = index_move(idx[1], idx[2], idx[5], t) if idx else None
    if move is None:
        raise DataProblem(f"No NIFTY candles for {day} up to {decision}. The market may be closed today.")

    daily = P.daily_table(store, ref, cfg)
    prev = daily[(daily["date"] == last) & U.eligible_mask(daily, cfg["universe"])].merge(
        ref[["isin", "symbol", "name", "key", "sector"]], on="isin").set_index("isin")
    rejected = {}
    if not replay:
        why = U.surveillance_block(ref, cfg["universe"]).set_axis(ref["isin"]).reindex(prev.index)
        rejected = why[why != ""].value_counts().to_dict()
        prev = prev[why == ""]
        if (ref["surveillance"] == "unknown").all():
            warn.append("NSE surveillance list not loaded (store/manual/sec_list.csv). GSM/ESM/ASM checks rely on the Upstox intraday list only.")
    if (prev["sector"] == "Unclassified").mean() > .5:
        warn.append("Most sectors are unclassified. Run: sectors")

    def one(item):
        isin, key = item
        try:
            got = _today(load(key), day)
        except ProviderError as exc:
            return isin, None, type(exc).__name__
        s = snapshot(*got[1:], t) if got else None
        return isin, s and {**s, "avg_cum_volume": _average_volume(store, key, day, t, calendar, cfg["features"]["rvol_days"])}, None

    with ThreadPoolExecutor(8) as pool:
        got = list(pool.map(one, prev["key"].items()))
    failed = sum(e is not None for *_, e in got)
    snaps = pd.DataFrame({i: s for i, s, _ in got if s}).T.astype(float)
    if len(prev) and failed / len(prev) > .2:
        raise DataProblem(f"{failed} of {len(prev)} stocks could not be fetched. Not ranking on partial data.")
    missing = len(prev) - len(snaps)
    if missing:
        warn.append(f"{missing} of {len(prev)} eligible stocks skipped: missing opening candles or no recent trade.")
    regimes = R.regime_table(nifty_d, store.load(P.BANK, "daily"), store.load(P.VIX, "daily"))
    reg = regimes.loc[last]
    x = cross_section(prev.drop(columns=["date", "ts"]), snaps, move, reg["nifty_atr_pct"]) if len(snaps) else prev.iloc[:0]
    val, resid = validation(store), daily[daily["date"] < day].pivot(index="date", columns="isin", values="resid")
    if len(x):
        x = x.join(model.two_part(x, cfg["score"])).sort_values("score", ascending=False)
    ranked, blocked, news = x, {}, {}
    pool_ = quality_floor(x, cfg["selection"]) if len(x) else x
    if not replay and len(pool_):
        head = pool_.head(40)
        q = spread_checks(provider.quotes(head["key"].tolist()), cfg, pd.Timestamp.now(tz="Asia/Kolkata"))
        q = q.reindex(head["key"]).set_axis(head.index)
        blocked = q["blocked"].fillna("no quote returned")
        blocked = blocked[blocked != ""].to_dict()
        with closing(store.db()) as db, db:
            db.executemany("INSERT OR REPLACE INTO spreads VALUES(?,?,?)",
                           [(now(), i, float(s)) for i, s in q["spread_pct"].dropna().items()])
        pool_ = head.assign(spread_pct=q["spread_pct"]).drop(index=list(blocked))
        try:
            from ..news_analysis.news import fetch
            top = pool_.head(15)
            news = fetch(store, provider, dict(zip(top["key"], top.index)))
            pending = [i for i, items in news.items() if any(n["results_pending"] for n in items)]
            blocked.update({i: "results may be due today (keyword match)" for i in pending})
            pool_ = pool_.drop(index=[i for i in pending if i in pool_.index])
        except ProviderError as exc:
            warn.append(f"News unavailable ({type(exc).__name__}). Check for results and announcements yourself.")
    s = cfg["selection"]
    table = pool_.reset_index(names="isin") if len(pool_) else pd.DataFrame(columns=["isin", "score"])
    chosen, notes = pick(table, s["max_picks"], val["gate"], Correlations(resid, cfg["features"]["corr_days"]).on(day),
                         s["max_correlation"], int(reg["trend"]) if val["direction_passes"] else 0, s["counter_trend_extra_direction"])
    names = prev["symbol"].to_dict()
    sectors = (ranked[ranked["sector"] != "Unclassified"].assign(m=lambda d: 100 * (d["last"] / d["open"] - 1)).groupby("sector")["m"]
               .agg(["mean", "size"]).query("size >= 4")["mean"].sort_values(ascending=False)) if len(ranked) else pd.Series(dtype=float)
    result = {
        "date": str(day), "decision": decision, "mode": "REPLAY" if replay else "LIVE", "data_until": f"{day} {decision} IST",
        "created_at": at.isoformat(timespec="seconds"), "validation": val, "regime": R.label(reg, day),
        "nifty": {"trend": float(reg["nifty_trend"]), "move_pct": move, "prev_close": float(reg["nifty_close"])},
        "bank_trend": float(reg["bank_trend"]), "vix": float(reg["vix"]), "vix_as_of": str(last),
        "breadth_pct": float(50 * (ranked["breadth"].iloc[0] + 1)) if len(ranked) else None,
        "sectors": sectors.round(2).to_dict(), "eligible": len(prev), "ranked": len(ranked), "warnings": warn,
        "rejected_counts": rejected,
        "rejections": [(names.get(i, i), w) for i, w in blocked.items()] + [(names.get(i, i), w) for i, w in notes],
        "picks": [detail(r, news.get(r["isin"], [])) for _, r in chosen.iterrows()],
        "table": ranked.head(50).reset_index(names="isin")[["isin", "symbol", "sector", "score", "movement", "direction", "rvol",
                 "atr_pct", "gap_atr", "open_return_atr", "residual_strength", "daily_trend"]].round(3).to_dict("records") if len(ranked) else []}
    if not replay:
        with closing(store.db()) as db, db:
            db.execute("DELETE FROM selections WHERE date=? AND decision=?", (str(day), decision))
            db.executemany("INSERT INTO selections VALUES(?,?,?,?,?,?,?,?,?,?)",
                           [(result["created_at"], str(day), decision, k, p["symbol"], p["isin"], p["score"], p["bias"], json.dumps(p), now())
                            for k, p in enumerate(result["picks"], 1)])
    return result


def detail(r: pd.Series, news: list[dict]) -> dict:
    side = "Bullish" if r["side"] > 0 else "Bearish"
    if abs(r["direction"]) < 0.2:
        side = "Neutral"
    up = r["side"] > 0
    why = [f"Volume is {r['rvol']:.1f} times normal for this time of day",
           f"{'Above' if r['last'] > r['vwap'] else 'Below'} VWAP by {abs(r['vwap_dist_atr']):.2f} ATR",
           f"{'Stronger' if r['residual_strength'] > 0 else 'Weaker'} than its market and sector by {abs(r['residual_strength']):.2f} ATR"]
    risks = []
    if up != (r["daily_trend"] > 0):
        risks.append("Today's move is against its daily trend")
    if up != (r["alignment"] > 0):
        risks.append("Today's market or sector is moving the other way")
    if abs(r["gap_atr"]) > 1:
        risks.append(f"Large opening gap ({r['gap_atr']:+.1f} ATR), which can reverse")
    if r["or_range_atr"] > .8:
        risks.append("Much of a normal day's range is already used")
    if r["rvol"] > 5 and not news:
        risks.append("Very unusual volume with no headline found: check announcements")
    f = lambda c: round(float(r[c]), 2)
    return {"isin": r["isin"], "symbol": r["symbol"], "company": r["name"], "sector": r["sector"], "score": round(float(r["score"]), 1),
            "movement": f("movement"), "direction": f("direction"), "bias": side, "price": f("last"), "rvol": f("rvol"),
            "atr": f("atr"), "atr_pct": f("atr_pct"), "vwap": f("vwap"), "vwap_dist_atr": f("vwap_dist_atr"), "vwap_rising": bool(r["vwap_change"] > 0),
            "relative_strength_atr": f("residual_strength"), "opening_drive": f("opening_drive"), "rsi_daily": f("rsi"), "adx_daily": f("adx"),
            "spread_pct": round(float(r["spread_pct"]), 3) if "spread_pct" in r and pd.notna(r["spread_pct"]) else None,
            "levels": {"Opening range high": f("or_high"), "Opening range low": f("or_low"), "Previous high": f("high"), "Previous low": f("low"),
                       "Previous close": f("close"), "5-day high": f("week_high"), "5-day low": f("week_low"), "Pivot": f("pivot")},
            "why": why, "risks": risks or ["No specific warning found. Ordinary market risk still applies"], "news": news[:3]}


def recheck(cfg, store, provider, decision: str) -> list[dict]:
    """Are today's picks still behaving as they did at the main decision?"""
    day, t, out = pd.Timestamp.now(tz="Asia/Kolkata").date(), minutes(decision), []
    ref = U.load_reference(store).set_index("isin")
    for r in store.query("SELECT * FROM selections WHERE date=? AND decision=?", (str(day), cfg["session"]["decision"])).itertuples():
        got, p = _today(provider.today_candles(ref.loc[r.isin, "key"]), day), json.loads(r.payload)
        s = snapshot(*got[1:], t) if got else None
        if s is None:
            status = "unknown: candles missing"
        else:
            sign = 1 if p["direction"] > 0 else -1
            level = p["levels"]["Opening range low" if sign > 0 else "Opening range high"]
            status = "invalidated: broke the far side of the opening range" if sign * (s["last"] - level) < 0 else \
                "weakened: crossed VWAP" if sign * (s["last"] - s["vwap"]) < 0 else "still valid"
        out.append({"symbol": r.symbol, "time": decision, "status": status, "price": s and s["last"]})
    return out


def score_history(cfg, store) -> int:
    """Fills in what happened to past live picks, once their candles are stored."""
    from ..backtesting.outcomes import outcome
    ref, n = U.load_reference(store).set_index("isin"), 0
    todo = store.query("SELECT s.* FROM selections s LEFT JOIN outcomes o USING(date, decision, rank) WHERE o.date IS NULL")
    for r in todo.itertuples():
        day, p = pd.Timestamp(r.date).date(), json.loads(r.payload)
        got = _today(store.load(ref.loc[r.isin, "key"], "1min", r.date[:7]), day) if r.isin in ref.index else None
        res = outcome(*got[1:-1], minutes(r.decision), minutes(cfg["session"]["outcome_end"]), p["atr"],
                      cfg["outcome"]["target_atr"], cfg["outcome"]["stop_atr"]) if got else None
        if res:
            up = p["direction"] > 0
            res.update(clean=res["clean_long" if up else "clean_short"], signed_move_pct=res["move_pct"] * (1 if up else -1))
            with closing(store.db()) as db, db:
                db.execute("INSERT OR REPLACE INTO outcomes VALUES(?,?,?,?)", (r.date, r.decision, r.rank, json.dumps(res)))
            n += 1
    return n
