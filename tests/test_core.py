import numpy as np
import pandas as pd
import pytest

from intraday_screener import config
from intraday_screener.backtesting.costs import charges_pct, round_trip_pct
from intraday_screener.backtesting.outcomes import outcome
from intraday_screener.data.store import Store
from intraday_screener.data.upstox import Upstox
from intraday_screener.data.provider import AuthError, InvalidInstrument
from intraday_screener.data.validate import clean
from intraday_screener.indicators.daily import daily_features
from intraday_screener.indicators.intraday import snapshot
from intraday_screener.scoring import model
from intraday_screener.scoring.selection import pick

M = np.arange(555, 930)


def bars(seed=0):
    rng = np.random.default_rng(seed)
    c = 100 + rng.normal(0, .05, len(M)).cumsum()
    o = np.r_[100, c[:-1]]
    return o, np.maximum(o, c) + .02, np.minimum(o, c) - .02, c, rng.integers(100, 1000, len(M)).astype(float)


def test_snapshot_never_sees_the_future():
    o, h, l, c, v = bars()
    base = snapshot(M, o, h, l, c, v, 570)
    k = 15
    changed = [np.r_[a[:k], a[k:] * 3] for a in (o, h, l, c, v)]
    assert snapshot(M, *changed, 570) == base
    assert base["last"] == c[14]


def test_snapshot_needs_the_opening_bar_and_a_fresh_last_bar():
    o, h, l, c, v = bars()
    assert snapshot(M[1:], *(a[1:] for a in (o, h, l, c, v)), 570) is None
    keep = M != 569
    assert snapshot(M[keep], *(a[keep] for a in (o, h, l, c, v)), 570) is None


def test_daily_features_never_see_the_future():
    rng = np.random.default_rng(1)
    c = 100 * np.exp(rng.normal(0, .02, 400).cumsum())
    df = pd.DataFrame({"ts": pd.date_range("2022-01-03", periods=400, freq="B"), "open": c, "high": c * 1.01,
                       "low": c * .99, "close": c, "volume": rng.integers(1000, 9000, 400).astype(float)})
    after = df.copy()
    after.loc[300:, ["open", "high", "low", "close", "volume"]] *= 5
    pd.testing.assert_frame_equal(daily_features(df).iloc[:300], daily_features(after).iloc[:300])


def test_outcome_target_stop_and_same_bar_tie():
    n = len(M)
    flat = np.full(n, 100.0)
    h, l = flat.copy(), flat.copy()
    h[100] = 101
    r = outcome(M, flat, h, l, flat, 570, 910, atr=2)
    assert (r["clean_long"], r["clean_short"]) == (1, 0) and r["up_atr"] == .5
    l[100] = 99.4
    assert outcome(M, flat, h, l, flat, 570, 910, atr=2)["clean_long"] == 0


def test_outcome_ignores_bars_before_entry_and_after_1510():
    flat = np.full(len(M), 100.0)
    h = flat.copy()
    h[:16] = 200          # up to and including the 09:30 bar
    h[M >= 910] = 200
    assert outcome(M, flat, h, flat, flat, 570, 910, atr=2)["up_atr"] == 0


def test_random_walk_scores_below_one_third():
    rng = np.random.default_rng(0)
    wins = []
    for _ in range(3000):
        c = 100 + rng.normal(0, .06, len(M)).cumsum()
        wins.append(outcome(M, c, c, c, c, 570, 910, atr=1.5)["clean_long"])
    assert .20 < np.mean(wins) < .345


def test_costs_match_the_research_document():
    c = config.load()["costs"]
    assert charges_pct(c, 100_000) == pytest.approx(.083, abs=.001)
    assert charges_pct(c, 25_000) == pytest.approx(.224, abs=.001)
    assert round_trip_pct(c) == pytest.approx(.083 + .06, abs=.001)


def day(n=30, seed=0):
    rng = np.random.default_rng(seed)
    d = pd.DataFrame(rng.normal(size=(n, 8)), columns=["rvol", "range_forecast", "expansion", "opening_drive",
                     "residual_strength", "alignment", "daily_trend", "open_return_atr"])
    d["isin"] = [f"I{i:02d}" for i in range(n)]
    d["sector"] = [f"S{i % 5}" for i in range(n)]
    return d


W = config.load()["score"]


def test_score_is_symmetric_and_bounded():
    d = day()
    s = model.two_part(d, W)
    flipped = d.assign(**{c: -d[c] for c in ["opening_drive", "residual_strength", "alignment", "daily_trend"]})
    f = model.two_part(flipped, W)
    np.testing.assert_allclose(s["score"], f["score"])
    np.testing.assert_allclose(s["direction"], -f["direction"])
    assert s["score"].between(0, 100).all()


def test_pick_rules():
    d = day().join(model.two_part(day(), W))
    chosen, _ = pick(d)
    assert len(chosen) == 2 and chosen["sector"].nunique() == 2
    assert chosen["score"].iloc[0] == d["score"].max()
    assert len(pick(d, corr=lambda a, b: .9)[0]) == 1
    assert pick(d, min_score=101)[0].empty
    assert pick(d.iloc[:0])[0].empty


def test_clean_reports_and_removes_bad_bars():
    ts = pd.date_range("2024-01-01 09:15", periods=4, freq="min", tz="Asia/Kolkata")
    df = pd.DataFrame({"ts": ts[[0, 0, 1, 2]], "open": [1, 1, 1, 0], "high": [2, 2, .5, 2], "low": [1, 1, 1, 1],
                       "close": [1, 1, 1, 1], "volume": [1, 1, 1, 1]})
    out, info = clean(df)
    assert len(out) == 1 and info["duplicates"] == 1 and info["bad_bars"] == 2 and info["status"] == "cleaned"


class FakeHttp:
    def __init__(self, *replies):
        self.replies, self.headers = list(replies), {}

    def get(self, *a, **k):
        code, body = self.replies.pop(0)
        return type("R", (), {"status_code": code, "text": str(body), "json": lambda self: body})()


def test_client_errors(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda s: None)
    ok = {"data": {"candles": [["2024-01-01T09:16:00+05:30", 1, 2, 1, 2, 5, 0], ["2024-01-01T09:15:00+05:30", 1, 2, 1, 2, 5, 0]]}}
    df = Upstox(None, 0, FakeHttp((429, ""), (200, ok))).candles("K", "minutes", 1, "a", "b")
    assert df["ts"].is_monotonic_increasing and str(df["ts"].dt.tz) == "Asia/Kolkata"
    with pytest.raises(InvalidInstrument):
        Upstox(None, 0, FakeHttp((400, "UDAPI100011"))).candles("K", "days", 1, "a", "b")
    with pytest.raises(AuthError):
        Upstox("t", 0, FakeHttp((401, ""))).candles("K", "days", 1, "a", "b")
    with pytest.raises(AuthError, match=".env"):
        Upstox(None, 0, FakeHttp()).quotes(["K"])


def test_store_roundtrip(tmp_path):
    st = Store(tmp_path)
    ts = pd.date_range("2024-01-01 09:15", periods=3, freq="min", tz="Asia/Kolkata")
    df = pd.DataFrame({"ts": ts, "open": 1., "high": 1., "low": 1., "close": 1., "volume": 5})
    st.save("NSE_INDEX|Nifty 50", "1min", "2024-01", df, "test")
    assert len(st.load("NSE_INDEX|Nifty 50", "1min", "2024-01")) == 3
    assert ("NSE_INDEX|Nifty 50", "2024-01") in st.done("1min")
    assert st.load("missing", "daily").empty


def test_no_order_endpoints_in_code():
    import pathlib
    src = "".join(p.read_text(encoding="utf-8") for p in pathlib.Path("intraday_screener").rglob("*.py"))
    assert "/order" not in src and "place_order" not in src
