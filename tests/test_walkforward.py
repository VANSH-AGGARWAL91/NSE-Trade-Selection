import numpy as np
import pandas as pd

from intraday_screener import config
from intraday_screener.backtesting import ml, walkforward as W
from intraday_screener.data.store import Store


def fake_panel(edge, days, n=30, seed=0):
    r = np.random.default_rng(seed)
    dates = np.repeat([d.date() for d in days], n)
    size = len(dates)
    p = pd.DataFrame({c: r.normal(size=size) for c in set(W.MOVE + W.SIDE + ml.SIZE + ["traded_value_cr"])})
    p["traded_value_cr"], p["rsi"] = r.uniform(25, 100, size), r.uniform(20, 80, size)
    p[["opening_drive", "alignment", "daily_trend"]] = np.tanh(p[["opening_drive", "alignment", "daily_trend"]])
    p["rvol"] = np.exp(p["rvol"])
    p["date"], p["decision"], p["trend"], p["high_vol"] = dates, 570, 0, False
    p["isin"], p["sector"] = np.tile([f"I{i}" for i in range(n)], len(days)), np.tile([f"S{i % 6}" for i in range(n)], len(days))
    drive = np.sign(p["opening_drive"] + p["residual_strength"])
    up = r.random(size) < .5 + edge * drive
    p["clean_long"], p["clean_short"] = (up & (r.random(size) < .5)).astype(float), (~up & (r.random(size) < .5)).astype(float)
    p["move_atr"] = np.where(up, 1, -1) * r.uniform(0, 1, size)
    p["move_pct"], p["up_atr"], p["down_atr"] = 2 * p["move_atr"], p["move_atr"].clip(0) + .1, (-p["move_atr"]).clip(0) + .1
    p["range_atr"] = 1 + .2 * np.log(p["rvol"]).clip(-2, 2) + .1 * r.normal(size=size)
    p["range_pct"], p["realised_vol_pct"] = 2 * p["range_atr"], 1.
    return p


def run(tmp_path, edge):
    cfg = config.load()
    cfg["backtest"].update(first_test="2025-07-01", bootstrap=300)
    cfg["session"]["alternatives"] = []
    st = Store(tmp_path)
    days = pd.bdate_range("2025-01-01", "2026-01-20")
    p = fake_panel(edge, days)
    p.loc[pd.to_datetime(p["date"]) >= "2026-01-01", "clean_long"] = 1.0      # must never be used
    p.to_parquet(tmp_path / "panel.parquet")
    pd.DataFrame(np.random.default_rng(1).normal(size=(len(days), 30)), index=[d.date() for d in days],
                 columns=[f"I{i}" for i in range(30)]).to_parquet(tmp_path / "resid.parquet")
    return W.run(st, cfg)


def test_finds_a_planted_edge_and_keeps_2026_locked(tmp_path):
    r = run(tmp_path, .3)
    assert r["verdict"]["direction_passes"] and r["verdict"]["movement_passes"]
    assert r["period"][1] < "2026-01-01"
    assert "two_part" in W.text(r)


def test_does_not_find_direction_in_noise(tmp_path):
    r = run(tmp_path, 0)
    assert not r["verdict"]["direction_passes"]


def test_deflated_sharpe_is_lower_with_more_trials():
    x = np.random.default_rng(0).normal(.1, 1, 500)
    assert W.deflated_sharpe(x, [0, .1]) > W.deflated_sharpe(x, list(np.random.default_rng(1).normal(0, .1, 50)))


def test_day_where_nothing_passes_the_floor_is_skipped():
    from intraday_screener.backtesting.evaluate import score_panel, select
    cfg = config.load()
    p = fake_panel(0, pd.bdate_range("2025-01-01", periods=3))
    p.loc[p["date"] == p["date"].iloc[0], "rvol"] = .5
    got = select(score_panel(p, "two_part", cfg), cfg, None, trend_rule=True)
    assert p["date"].iloc[0] not in set(got["date"]) and len(got)
