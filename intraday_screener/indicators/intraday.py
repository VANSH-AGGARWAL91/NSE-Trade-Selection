"""Intraday snapshot for one stock-day, as known at a decision time.

Bars are stamped with their START, so the bar 09:29 is the last one complete at 09:30.
"""
import numpy as np

OPEN_MIN = 9 * 60 + 15


def minutes(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def snapshot(mins, o, h, l, c, v, decision: int, max_missing=2) -> dict | None:
    """Arrays for one day sorted by minute-of-day. None means the opening data is not good enough."""
    k = np.searchsorted(mins, decision)                 # bars with start < decision
    start = np.searchsorted(mins, OPEN_MIN)
    need = decision - OPEN_MIN
    n = k - start
    if n <= 0 or mins[start] != OPEN_MIN or need - n > max_missing or mins[k - 1] != decision - 1:
        return None
    o, h, l, c, v = (a[start:k] for a in (o, h, l, c, v))
    vol = v.sum()
    if vol <= 0:
        return None
    hi, lo, last = h.max(), l.min(), c[-1]
    vwap = float(((h + l + c) / 3 * v).sum() / vol)
    half = n // 2
    vwap_half = float(((h[:half] + l[:half] + c[:half]) / 3 * v[:half]).sum() / v[:half].sum()) if half and v[:half].sum() else vwap
    return {"open": float(o[0]), "last": float(last), "or_high": float(hi), "or_low": float(lo), "cum_volume": float(vol),
            "vwap": vwap, "vwap_change": vwap - vwap_half,
            "or_position": float(2 * (last - lo) / (hi - lo) - 1) if hi > lo else 0.0}
