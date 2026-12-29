from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from intraday_screener import config
from intraday_screener.reports import daily as report
from intraday_screener.stock_scanner import scan
from tests.test_scan import DAYS, world  # noqa: F401
from tests.test_walkforward import run as fake_backtest

APP = str(Path(report.__file__).with_name("dashboard.py"))


def open_app(monkeypatch, store_dir, reports_dir):
    cfg = config.load()
    cfg["paths"].update(store=store_dir, reports=reports_dir)
    monkeypatch.setattr(config, "load", lambda path=None: cfg)
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception, at.exception
    return at


def test_empty_dashboard_says_what_to_run(monkeypatch, tmp_path):
    (tmp_path / "s").mkdir(), (tmp_path / "r").mkdir()
    at = open_app(monkeypatch, tmp_path / "s", tmp_path / "r")
    assert any("No scan yet" in i.value for i in at.info) and any("No backtest yet" in i.value for i in at.info)


def test_dashboard_shows_picks_and_backtest(monkeypatch, world, tmp_path):  # noqa: F811
    cfg, st = world
    report.save(scan.run(cfg, st, None, "09:30", DAYS[-1].date()), tmp_path)
    (tmp_path / "bt").mkdir()
    fake_backtest(tmp_path / "bt", .3)
    (tmp_path / "bt" / "results.json").replace(st.root / "results.json")
    try:
        at = open_app(monkeypatch, st.root, tmp_path)
    finally:
        (st.root / "results.json").unlink()
    assert "S7" in [s.value for s in at.subheader]
    assert any("Not today's selection" in e.value and "13 June 2025" in e.value for e in at.error)
    assert any("Walk-forward test" in c.value for c in at.caption)
