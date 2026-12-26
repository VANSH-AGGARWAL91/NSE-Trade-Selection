"""Market activity app: the sums, and every view opening without an error on the stored data."""
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from market_activity import data


def candles(vols, start=100.0):
    n = len(vols)
    return pd.DataFrame({"open": start, "high": 110.0, "low": 95.0, "close": [start] * (n - 1) + [105.0], "volume": vols})


def test_usual_excludes_today():
    d = data.add_activity(candles([100] * 20 + [300]))
    assert d["times_usual"].iloc[-1] == 3 and d["change"].iloc[-1] == pytest.approx(5)
    assert d["swing"].iloc[-1] == pytest.approx(15)
    assert d["times_usual"].iloc[:10].isna().all()


def minutes(day, volume, price=100.0):
    return pd.DataFrame({"date": day, "minute": range(555, 930), "open": price, "high": price + 1, "low": price - 1, "close": price, "volume": volume})


def test_day_pattern_adds_to_100():
    p = data.day_pattern(pd.concat([minutes(date(2025, 1, 1), 10), minutes(date(2025, 1, 2), 50)]))
    assert len(p) == 25 and p["share"].sum() == pytest.approx(100) and p.index[0] == "09:15"
    assert p["swing"].iloc[0] == pytest.approx(2)


def test_intraday_usual_and_average(monkeypatch):
    m = pd.concat([minutes(date(2025, 1, 1), 10), minutes(date(2025, 1, 2), 30, 200.0), minutes(date(2025, 1, 3), 999)])
    monkeypatch.setattr(data, "minutes_for", lambda *a: m)
    x = data.intraday(None, "k", date(2025, 1, 2))
    assert len(x) == 75 and (x["usual"] == 50).all() and (x["volume"] == 150).all()   # later days are not used
    assert x["average_paid"].iloc[-1] == pytest.approx(200)


@pytest.mark.skipif(not (data.get_store().root / "reference.parquet").exists(), reason="no stored data")
@pytest.mark.parametrize("view", ["Whole market", "One stock", "Busiest times of day"])
def test_views_open(view):
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(Path(data.__file__).parent / "app.py"), default_timeout=120)
    at.session_state["view"] = view
    at.run()
    assert not at.exception and at.title[0].value == "Market activity"


def test_online_store_downloads_once_and_needs_no_token(tmp_path):
    from market_activity.online import OnlineStore

    class Fake:
        calls = 0

        def candles(self, key, unit, interval, start, end):
            self.calls += 1
            return candles([100] * 5).assign(ts=pd.date_range("2025-01-01", periods=5, tz="Asia/Kolkata"))[
                ["ts", "open", "high", "low", "close", "volume"]]
    s = OnlineStore(Fake(), tmp_path)
    assert len(s.load("NSE_EQ|X", "daily")) == 5 and len(s.load("NSE_EQ|X", "daily")) == 5
    assert s.provider.calls == 1 and len(s.months()) == 12 and len(s.reference()) == 500
    assert OnlineStore(root=tmp_path).provider.token is None
