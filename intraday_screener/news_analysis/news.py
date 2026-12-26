"""Archives headlines and tags them by keyword. Tags are rules, not facts: news carries no score weight."""
import hashlib
import json
import re
from contextlib import closing

import pandas as pd

from ..data.store import now

TAGS = {"results": r"\bQ[1-4]\b|quarterly|results|net profit|earnings", "order win": r"\border(s)?\b|contract|bags|wins",
        "M&A": r"acqui|merger|demerg|stake|takeover", "regulatory": r"SEBI|RBI|penalty|probe|tax demand|USFDA|court",
        "block or bulk deal": r"block deal|bulk deal|offload", "promoter": r"promoter|pledge"}
PENDING = r"(results?|earnings).{0,40}\b(today|due|ahead|preview|to (announce|report|declare))|(today|to (announce|report|declare)).{0,40}\b(results?|earnings)"


def fetch(store, provider, keys: dict[str, str], hours=36) -> dict[str, list[dict]]:
    """keys: instrument key -> isin. Returns recent tagged headlines per isin and archives all of them."""
    out, rows, cutoff = {}, [], pd.Timestamp.now(tz="Asia/Kolkata") - pd.Timedelta(hours=hours)
    for n in provider.news(list(keys)):
        isin = keys.get(n["instrument_key"])
        when = pd.to_datetime(n.get("published_time"), unit="ms", utc=True)
        if isin is None or pd.isna(when):
            continue
        when, title = when.tz_convert("Asia/Kolkata"), n.get("heading") or ""
        rows.append((hashlib.sha1(f"{isin}{n.get('article_link')}{title}".encode()).hexdigest(), isin, when.isoformat(), now(), json.dumps(n)))
        if when >= cutoff:
            text = f"{title} {n.get('summary') or ''}"
            out.setdefault(isin, []).append({
                "title": title, "link": n.get("article_link"), "published": when.strftime("%d %b %H:%M"), "source": "Upstox News",
                "tags": [t for t, r in TAGS.items() if re.search(r, text, re.I)],
                "results_pending": when.date() == pd.Timestamp.now(tz="Asia/Kolkata").date() and bool(re.search(PENDING, text, re.I))})
    with closing(store.db()) as db, db:
        db.executemany("INSERT OR IGNORE INTO news VALUES(?,?,?,?,?)", rows)
    return out
