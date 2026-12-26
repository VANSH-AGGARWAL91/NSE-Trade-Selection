import numpy as np
import pandas as pd

from intraday_screener.backtesting import panel as P
from intraday_screener.backtesting.evaluate import Correlations, attach_results, by_day_ci
from intraday_screener.data.store import Store
from intraday_screener.stock_scanner.features import cross_section


def prev(n=30):
    i = [f"I{k:02d}" for k in range(n)]
    return pd.DataFrame({"close": 100., "atr": 2., "atr_pct": 2., "range_forecast": np.linspace(1, 3, n), "daily_trend": 0.1,
                         "beta": 1., "sector": ["A"] * (n // 2) + ["Unclassified"] * (n - n // 2), "traded_value_cr": 50.}, index=i)


def snap(n=30, seed=0):
    r = np.random.default_rng(seed)
    last = 100 + r.normal(0, 1, n)
    return pd.DataFrame({"open": 100., "last": last, "or_high": np.maximum(last, 100) + .1, "or_low": np.minimum(last, 100) - .1,
                         "cum_volume": r.uniform(1, 9, n), "avg_cum_volume": 2., "vwap": 100., "or_position": np.sign(last - 100) * .8},
                        index=[f"I{k:02d}" for k in range(n)])


def test_cross_section_values_and_bad_rows():
    s = snap()
    s.loc["I03", "open"] = 60            # looks like an unadjusted split
    s.loc["I04", "avg_cum_volume"] = np.nan
    x = cross_section(prev(), s, .1, 1.)
    assert "I03" not in x.index and "I04" not in x.index and len(x) == 28
    assert np.isclose(x.loc["I05", "rvol"], s.loc["I05", "cum_volume"] / 2)
    assert x["alignment"].between(-1, 1).all() and x["opening_drive"].between(-1, 1).all()


def test_cross_section_empty():
    assert cross_section(prev(), snap().iloc[:0], .1, 1.).empty


def test_sector_residual_leaves_the_stock_itself_out():
    p, s = prev(6).assign(sector="A"), snap(6)
    s["last"] = [101, 100, 100, 100, 100, 100]
    x = cross_section(p, s, 0., 1.)
    assert np.isclose(x.loc["I00", "residual_strength"], 1 / 2)


def test_stock_days_rvol_uses_prior_sessions_and_holdout_is_locked(tmp_path):
    st = Store(tmp_path)
    days = pd.bdate_range("2025-12-01", "2026-01-15")
    for month, ds in pd.Series(days, index=days).groupby(days.strftime("%Y-%m")):
        ts = np.concatenate([pd.date_range(d + pd.Timedelta("9h15min"), periods=375, freq="min", tz="Asia/Kolkata") for d in ds])
        vol = np.concatenate([np.full(375, 10. * (list(days).index(d) + 1)) for d in ds])
        st.save("K|1", "1min", month, pd.DataFrame({"ts": pd.DatetimeIndex(ts), "open": 100., "high": 100.5, "low": 99.5,
                                                   "close": 100., "volume": vol}), "t")
    cal = [d.date() for d in days]
    out = P.stock_days(str(tmp_path), "K|1", "I", {d: 2. for d in cal}, cal, [570], 910, 14, .5, .25, pd.Timestamp("2026-01-01").date())
    out = out.set_index("date")
    assert out["avg_cum_volume"].iloc[:9].isna().all()
    assert np.isclose(out["avg_cum_volume"].iloc[14], 150 * np.mean(range(1, 15)))
    late = out.index >= pd.Timestamp("2026-01-01").date()
    assert out.loc[late, "clean_long"].isna().all() and out.loc[~late, "clean_long"].notna().all()


def test_correlation_uses_only_the_past():
    r = np.random.default_rng(0).normal(size=(100, 2))
    d = [x.date() for x in pd.bdate_range("2024-01-01", periods=100)]
    a = pd.DataFrame(r, index=d, columns=["a", "b"])
    b = a.copy()
    b.iloc[70:] = 9
    assert Correlations(a).on(d[70])("a", "b") == Correlations(b).on(d[70])("a", "b")


def test_results_follow_the_side_and_ci_covers_the_mean():
    u = pd.DataFrame({"date": np.repeat(range(50), 4), "clean_long": 1., "clean_short": 0., "move_atr": .5, "move_pct": 1.,
                      "up_atr": .6, "down_atr": .1, "range_atr": .7, "range_pct": 1.4})
    p = attach_results(u.iloc[::4].assign(side=-1), u)
    assert p["clean"].eq(0).all() and p["signed_move_pct"].eq(-1).all() and p["mfe_atr"].eq(.1).all()
    assert p["clean_random"].eq(.5).all()
    m, lo, hi = by_day_ci(p, "clean")
    assert lo <= m <= hi
