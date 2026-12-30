"""Sends the day's picks to the owner's own Telegram chat. Only sends: it never reads signals from Telegram."""
import logging
import os

import requests
from dotenv import load_dotenv, set_key

from .. import config
from ..indicators.intraday import minutes

log = logging.getLogger("telegram")
ENV = config.ROOT / ".env"


class TelegramError(RuntimeError):
    pass


def settings() -> tuple[str, str]:
    load_dotenv(ENV)
    return tuple((os.getenv(k) or "").strip() for k in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"))


def _call(token: str, method: str, **data):
    # The token is part of the address, so an error must never include the address or the original exception.
    try:
        r = requests.post(f"https://api.telegram.org/bot{token}/{method}", json=data, timeout=20)
        body = r.json()
    except (requests.RequestException, ValueError) as exc:
        problem = type(exc).__name__
    else:
        if body.get("ok"):
            return body["result"]
        problem = body.get("description", f"HTTP {r.status_code}")
    raise TelegramError(f"Telegram {method} failed: {problem}")


def send(text: str) -> bool:
    """False if Telegram is not set up or the message fails. Never stops the scan."""
    token, chat = settings()
    if not (token and chat):
        return False
    try:
        _call(token, "sendMessage", chat_id=chat, text=text[:4000], disable_web_page_preview=True)
    except TelegramError as exc:
        log.warning("%s", exc)
        return False
    return True


def message(r: dict) -> str:
    proven = r["validation"]["direction_passes"]
    out = [f"Stock selection for {r['date']}", f"Prices as of {r['decision']}. NIFTY {r['nifty']['move_pct']:+.2f}% since open."]
    sent = r["created_at"][11:16]
    if minutes(sent) - minutes(r["decision"]) > 15:
        out.append(f"LATE: this ran at {sent}. Prices have moved since {r['decision']}, so check the current ones.")
    if not r["picks"]:
        out += ["", "NO TRADE CANDIDATES. No stock passed every check today."]
    for k, p in enumerate(r["picks"], 1):
        v = p["levels"]
        out += ["", f"{k}. {p['symbol']} at Rs {p['price']}", f"Direction guess: {p['bias']}" + ("" if proven else " (unproven)"),
                f"Score {p['score']}/100, volume {p['rvol']}x normal, usual daily move {p['atr_pct']}%",
                f"Opening range {v['Opening range low']} to {v['Opening range high']}", f"Risks: {'; '.join(p['risks'])}"]
        out += [f"News: {n['title']}" for n in p["news"][:1]]
    out += [""] + [f"Data warning: {w}" for w in r["warnings"] if "daily data" in w]
    return "\n".join(out + [f"{r['validation']['text']}.", "This is a stock screen, not an order or advice."])


def connect(chat_id: str | None = None) -> str:
    """Finds the owner's chat with the bot, saves its id in .env and sends a test message."""
    token, _ = settings()
    if not token:
        raise TelegramError("TELEGRAM_BOT_TOKEN is missing. Add it to the .env file first")
    chats = {str(m["chat"]["id"]): m["chat"].get("first_name", "") for u in _call(token, "getUpdates")
             if (m := u.get("message")) and m["chat"]["type"] == "private"}
    if not chats:
        raise TelegramError("No message found. Open your bot in Telegram, press Start, send it 'hi', then run this again")
    if chat_id is None and len(chats) > 1:
        raise TelegramError(f"More than one person has messaged this bot: {chats}. Run again with --chat and your number")
    chat_id = chat_id or next(iter(chats))
    if chat_id not in chats:
        raise TelegramError("That number has not messaged this bot")
    _call(token, "sendMessage", chat_id=chat_id, text="Connected. Your daily stock selection will arrive here.")
    set_key(ENV, "TELEGRAM_CHAT_ID", chat_id, quote_mode="never")
    return chats[chat_id]
