"""Resumable downloads. Safe to stop and restart: finished pieces are skipped."""
import logging
from datetime import date

import pandas as pd

from .provider import InvalidInstrument, ProviderError

log = logging.getLogger("download")
INDICES = ["Nifty 50", "Nifty 500", "Nifty Bank", "India VIX"]
SECTOR_INDICES = ["Nifty Auto", "Nifty Fin Service", "Nifty FMCG", "Nifty IT", "Nifty Media", "Nifty Metal", "Nifty Pharma",
                  "Nifty PSU Bank", "Nifty Pvt Bank", "Nifty Realty", "Nifty Energy", "Nifty Infra", "NIFTY OIL AND GAS",
                  "NIFTY HEALTHCARE", "NIFTY CONSR DURBL"]


def index_keys(names):
    return [f"NSE_INDEX|{n}" for n in names]


def _run(provider, store, jobs, freq, unit):
    """jobs: list of (key, period, start, end)."""
    failed = 0
    for i, (key, period, start, end) in enumerate(jobs, 1):
        try:
            store.save(key, freq, period, provider.candles(key, unit, 1, start, end), provider.name)
        except InvalidInstrument:
            store.record(key, freq, period, provider.name, {"status": "invalid_instrument"})
        except ProviderError as exc:
            failed += 1
            log.warning("not saved, will retry next run: %s", exc)
        if i % 100 == 0 or i == len(jobs):
            log.info("%s %d/%d failed=%d last=%s %s", freq, i, len(jobs), failed, period, key)
    return failed


def daily(provider, store, keys, start: date, end: date, refresh=False):
    have = set() if refresh else {k for k, _ in store.done("daily")}
    return _run(provider, store, [(k, "all", start, end) for k in keys if k not in have], "daily", "days")


def minute(provider, store, wanted: dict[str, set[str]], last_day: date):
    """wanted: month 'YYYY-MM' -> keys. Oldest month first, so partial history is usable."""
    have = store.complete_months()
    jobs = []
    for month in sorted(wanted):
        p = pd.Period(month)
        end = min(p.end_time.date(), last_day)
        jobs += [(k, month, p.start_time.date(), end) for k in sorted(wanted[month]) if (k, month) not in have]
    log.info("%d minute files to fetch", len(jobs))
    return _run(provider, store, jobs, "1min", "minutes")
