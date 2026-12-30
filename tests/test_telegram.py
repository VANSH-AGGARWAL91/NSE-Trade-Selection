import argparse

import pytest
import requests

from intraday_screener import main
from intraday_screener.reports import telegram as tg

PICK = {"symbol": "ABC", "price": 51.6, "bias": "Bearish", "score": 90.2, "rvol": 2.95, "atr_pct": 4.07, "risks": ["Large gap"], "news": [],
        "levels": {"Opening range low": 51.2, "Opening range high": 53.9}}
REPORT = {"date": "2026-12-30", "decision": "09:30", "created_at": "2026-12-30T09:30:08+05:30", "nifty": {"move_pct": -.28}, "warnings": [], "picks": [PICK],
          "validation": {"direction_passes": False, "text": "Direction is UNPROVEN"}}


class Reply:
    status_code = 200

    def __init__(self, body):
        self.body = body

    def json(self):
        return self.body


def test_message_has_picks_and_caveats():
    text = tg.message(REPORT)
    for part in ("2026-12-30", "ABC at Rs 51.6", "Bearish (unproven)", "UNPROVEN", "not an order"):
        assert part in text
    assert "NO TRADE CANDIDATES" in tg.message({**REPORT, "picks": []})
    assert "LATE" not in text
    assert "LATE: this ran at 13:05" in tg.message({**REPORT, "created_at": "2026-12-30T13:05:00+05:30"})


def test_send_failure_is_quiet_and_never_shows_the_token(monkeypatch, caplog):
    monkeypatch.setattr(tg, "settings", lambda: ("SECRET", "1"))

    def broken(url, **k):
        raise requests.ConnectionError(url)
    monkeypatch.setattr(requests, "post", broken)
    assert tg.send("x") is False
    assert "ConnectionError" in caplog.text and "SECRET" not in caplog.text
    monkeypatch.setattr(tg, "settings", lambda: ("", ""))
    assert tg.send("x") is False


def test_connect_saves_the_only_chat_and_refuses_to_guess(monkeypatch, tmp_path):
    env, people = tmp_path / ".env", [7]
    env.write_text("UPSTOX_ANALYTICS_TOKEN=keep")        # no line break at the end, as in the real file
    monkeypatch.setattr(tg, "ENV", env)
    monkeypatch.setattr(tg, "settings", lambda: ("T", ""))
    monkeypatch.setattr(requests, "post", lambda url, **k: Reply({"ok": True, "result": [
        {"message": {"chat": {"id": i, "type": "private", "first_name": "A"}}} for i in people]}))
    assert tg.connect() == "A"
    assert env.read_text().split() == ["UPSTOX_ANALYTICS_TOKEN=keep", "TELEGRAM_CHAT_ID=7"]
    people.append(8)
    with pytest.raises(tg.TelegramError, match="More than one"):
        tg.connect()


def test_a_crash_in_the_morning_run_is_reported(monkeypatch):
    sent = []
    monkeypatch.setattr(tg, "send", sent.append)
    monkeypatch.setattr(main, "context", lambda: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        main.cmd_today(argparse.Namespace())
    assert "FAILED" in sent[0]
