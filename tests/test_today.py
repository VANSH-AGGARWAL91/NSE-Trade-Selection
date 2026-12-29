import argparse

import pandas as pd
import pytest

from intraday_screener import config, main


@pytest.mark.parametrize("clock, stored, fetches, waits, scans", [
    ("2026-12-30 09:16", "2026-12-28", 1, True, 1),     # yesterday is missing: fetch, wait for 09:30, scan
    ("2026-12-30 09:40", "2026-12-29", 0, False, 1),    # up to date and past 09:30: scan at once
    ("2026-12-28 09:40", "2026-12-25", 0, False, 1),    # on Monday, Friday is the previous session
    ("2026-12-30 23:00", "2026-12-28", 0, False, 0),    # after the close
    ("2026-12-27 10:00", "2026-12-25", 0, False, 0)])   # Sunday
def test_today_fetches_waits_and_scans(monkeypatch, clock, stored, fetches, waits, scans):
    calls, slept = [], []
    store = argparse.Namespace(load=lambda *a: pd.DataFrame({"ts": [pd.Timestamp(stored, tz="Asia/Kolkata")]}))
    monkeypatch.setattr(main, "context", lambda: (config.load(), store, None))
    monkeypatch.setattr(main, "cmd_prepare", lambda a: calls.append(("prepare", a.quick)))
    monkeypatch.setattr(main, "cmd_scan", lambda a: calls.append(("scan", a.replay)))
    monkeypatch.setattr("time.sleep", slept.append)
    at = pd.Timestamp(clock, tz="Asia/Kolkata")
    monkeypatch.setattr(pd.Timestamp, "now", classmethod(lambda cls, tz=None: at))
    main.cmd_today(None)
    assert calls == [("prepare", True)] * fetches + [("scan", None)] * scans
    assert slept == ([14 * 60 + 8] if waits else [])
