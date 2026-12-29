import json

import numpy as np
import pandas as pd
import pytest

from intraday_screener import config
from intraday_screener.backtesting import panel as P
from intraday_screener.data.store import Store
from intraday_screener.data.universe import surveillance_block
from intraday_screener.news_analysis import news
from intraday_screener.reports import daily as report
from intraday_screener.stock_scanner import scan

N, DAYS = 30, pd.bdate_range("2025-01-01", "2025-06-13")


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    """30 stocks with real-shaped candles. Stock 7 opens strongly on heavy volume on the last day."""
    st, r = Store(tmp_path_factory.mktemp("w")), np.random.default_rng(0)
    cfg = config.load()
    ref = pd.DataFrame({"key": [f"K|{i}" for i in range(N)], "symbol": [f"S{i}" for i in range(N)], "name": "Co", "isin": [f"I{i}" for i in range(N)],
                        "series": "EQ", "sector": [f"Sec{i % 5}" for i in range(N)], "price_band": np.nan, "surveillance": "-", "mis_allowed": True})
    ref.to_parquet(st.root / "reference.parquet")

    def save(key, vol, boost=False, scale=.02):
        c = 500 * np.exp(r.normal(0, scale, len(DAYS)).cumsum())
        o = np.r_[500, c[:-1]]
        ts = DAYS.tz_localize("Asia/Kolkata")
        st.save(key, "daily", "all", pd.DataFrame({"ts": ts, "open": o, "high": np.maximum(o, c) * 1.01, "low": np.minimum(o, c) * .99, "close": c,
                                                  "volume": vol * 375.}), "t")
        parts = []
        for d, a, b in list(zip(DAYS, o, c))[-35:]:
            path = np.linspace(a, b, 375) + r.normal(0, a * .0003, 375)
            v = np.full(375, float(vol))
            if boost and d == DAYS[-1]:
                path[:15], v[:15] = np.linspace(a, a * 1.02, 15), vol * 6.
            op = np.r_[a, path[:-1]]
            parts.append(pd.DataFrame({"ts": pd.date_range(d + pd.Timedelta("9h15min"), periods=375, freq="min", tz="Asia/Kolkata"), "open": op,
                                       "high": np.maximum(op, path), "low": np.minimum(op, path), "close": path, "volume": v}))
        m = pd.concat(parts)
        for month, g in m.groupby(m["ts"].dt.strftime("%Y-%m")):
            st.save(key, "1min", month, g.reset_index(drop=True), "t")
    for i in range(N):
        save(f"K|{i}", 3000, i == 7)
    for k in (P.NIFTY, P.NIFTY500, P.BANK, P.VIX):
        save(k, 0, scale=.005)
    return cfg, st


def test_replay_finds_the_active_stock_and_report_is_complete(world):
    cfg, st = world
    r = scan.run(cfg, st, None, "09:30", DAYS[-1].date())
    assert r["picks"][0]["symbol"] == "S7" and r["picks"][0]["bias"] == "Bullish" and r["picks"][0]["rvol"] > 5
    text = report.markdown(r)
    for part in ("Market Regime", "Key Technical Levels", "Measured data", "Calculated indicators", "UNPROVEN", "not an order"):
        assert part in text
    json.dumps(r, default=str)
    assert st.query("SELECT * FROM selections").empty      # a replay is never recorded as a live pick


def test_live_scan_matches_the_backtest_panel(world):
    cfg, st = world
    p = P.build(st, cfg, workers=2)
    day = DAYS[-1].date()
    a = p[(p["date"] == day) & (p["decision"] == 570)].set_index("isin")
    b = pd.DataFrame(scan.run(cfg, st, None, "09:30", day)["table"]).set_index("isin")
    for c in ("rvol", "gap_atr", "open_return_atr", "residual_strength", "daily_trend"):
        np.testing.assert_allclose(a[c].reindex(b.index), b[c], atol=.0011)


def test_closed_market_gives_no_selection(world):
    cfg, st = world
    with pytest.raises(scan.DataProblem, match="closed"):
        scan.run(cfg, st, None, "09:30", pd.Timestamp("2025-06-14").date())


@pytest.mark.parametrize("clock, message", [("09:20", "before 09:30"), ("15:30", "market closed at 15:30"), ("23:00", "market closed at 15:30")])
def test_live_scan_only_runs_during_the_session(world, monkeypatch, clock, message):
    cfg, st = world
    at = pd.Timestamp(f"2025-06-16 {clock}", tz="Asia/Kolkata")
    monkeypatch.setattr(pd.Timestamp, "now", classmethod(lambda cls, tz=None: at))
    with pytest.raises(scan.DataProblem, match=message):
        scan.run(cfg, st, None, "09:30")


def test_quiet_day_returns_no_trade_candidates(world):
    cfg, st = world
    r = scan.run(cfg, st, None, "09:30", DAYS[-2].date())
    assert r["picks"] == [] and "NO TRADE CANDIDATES" in report.markdown(r)


def test_quote_checks():
    cfg, at = config.load(), pd.Timestamp("2026-12-28 09:30:10", tz="Asia/Kolkata")
    q = pd.DataFrame({"key": list("abcde"), "bid": [100, 100, None, 100, 100], "ask": [100.05, 101, 100, 100.05, 100.05], "lower_circuit": [80, 80, 80, 95, 80],
                      "upper_circuit": [120, 120, 120, 105, 120], "quote_time": ["2026-12-28T09:30:05+05:30"] * 4 + ["2026-12-28T09:20:00+05:30"]})
    out = scan.spread_checks(q, cfg, at)["blocked"]
    assert out.to_dict() == {"a": "", "b": "bid-ask spread too wide", "c": "no two-sided quote", "d": "price band too tight", "e": "stale quote"}


def test_surveillance_rules():
    ref = pd.DataFrame({"series": ["EQ", "BE", "EQ", "EQ", "EQ"], "price_band": [np.nan, 20, 5, 20, np.nan], "mis_allowed": [True, True, True, True, False],
                        "surveillance": ["-", "-", "-", "GSM STAGE - II", "-"]})
    w = surveillance_block(ref, config.load()["universe"]).tolist()
    assert w == ["", "not in the EQ series", "price band too tight", "GSM or ESM surveillance", "not on the Upstox intraday list"]


def test_news_tags_and_pending_results(tmp_path):
    ms = int(pd.Timestamp.now(tz="UTC").timestamp() * 1000)
    items = [{"instrument_key": "K", "heading": "ABC to announce Q3 results today", "published_time": ms, "article_link": "x"},
             {"instrument_key": "K", "heading": "ABC bags order worth Rs 500 crore", "published_time": ms, "article_link": "y"}]
    got = news.fetch(Store(tmp_path), type("Pr", (), {"news": lambda self, k: items})(), {"K": "I"})["I"]
    assert got[0]["results_pending"] and not got[1]["results_pending"] and "order win" in got[1]["tags"]
