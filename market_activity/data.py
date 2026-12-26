"""Reads the candles and works out how active each stock was."""
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from intraday_screener import config
from intraday_screener.data.provider import ProviderError
from intraday_screener.data.store import Store
from market_activity.online import OnlineStore

CACHE = Path(__file__).parent / "cache" / "daily.parquet"
NIFTY = "NSE_INDEX|Nifty 50"
OPEN, CLOSE = 555, 930      # 09:15 and 15:30, in minutes after midnight
USUAL_DAYS = 20


def get_store() -> Store:
    """The files on this PC, or an online store that downloads what it needs."""
    root = config.ROOT / "store"
    if os.getenv("MARKET_ACTIVITY_ONLINE") or not (root / "reference.parquet").exists():
        return OnlineStore()
    return Store(root)


def is_online(store) -> bool:
    return getattr(store, "online", False)


def signature(store) -> float:
    """Changes whenever a daily file or the stock list is updated. Online, it changes once a day."""
    if is_online(store):
        return store.today.toordinal()
    return max(p.stat().st_mtime for p in [*(store.root / "daily").glob("*.parquet"), store.root / "reference.parquet"])


def add_activity(d: pd.DataFrame) -> pd.DataFrame:
    """d: one stock's daily candles in date order. 'Usual' is the average of the previous 20 sessions, not today."""
    usual = d["volume"].shift().rolling(USUAL_DAYS, min_periods=10).mean()
    prev = d["close"].shift()
    return d.assign(change=100 * (d["close"] / prev - 1), swing=100 * (d["high"] - d["low"]) / prev,
                    usual_volume=usual, times_usual=d["volume"] / usual.where(usual > 0),
                    value_cr=d["close"] * d["volume"] / 1e7)


def daily_table(store) -> pd.DataFrame:
    """All stocks in one table. Built once, then again only when the stored data changes."""
    if is_online(store):
        store.fetch_daily()
        return combine(store, store.reference())
    if CACHE.exists() and CACHE.stat().st_mtime > signature(store):
        return pd.read_parquet(CACHE)
    out = combine(store, pd.read_parquet(store.root / "reference.parquet"))
    CACHE.parent.mkdir(exist_ok=True)
    out.to_parquet(CACHE)
    return out


def combine(store, ref: pd.DataFrame) -> pd.DataFrame:
    def one(r):
        try:
            d = store.load(r.key, "daily")
        except ProviderError:       # online only: this stock could not be downloaded
            return None
        return None if d.empty else add_activity(d).assign(key=r.key, symbol=r.symbol, name=r.name_, sector=r.sector)
    with ThreadPoolExecutor(8) as pool:
        parts = [x for x in pool.map(one, ref.rename(columns={"name": "name_"}).itertuples()) if x is not None]
    out = pd.concat(parts, ignore_index=True)
    out["date"] = out.pop("ts").dt.date
    for c in ("key", "symbol", "name", "sector"):
        out[c] = out[c].astype("category")
    return out


def on_day(daily: pd.DataFrame, day, min_value_cr: float) -> pd.DataFrame:
    """Stocks with enough money traded that day and enough history to know what is usual."""
    d = daily[daily["date"] == day]
    return d[d["value_cr"] >= min_value_cr].dropna(subset=["change", "times_usual"]).sort_values("times_usual", ascending=False)


def by_sector(day: pd.DataFrame, min_stocks=4) -> pd.DataFrame:
    g = day[day["sector"] != "Unclassified"].groupby("sector", observed=True)
    s = g.agg(stocks=("symbol", "size"), change=("change", "median"), times_usual=("times_usual", "median"), value_cr=("value_cr", "sum"))
    return s[s["stocks"] >= min_stocks].sort_values("change", ascending=False)


def minute_months(store, key) -> list[str]:
    if is_online(store):
        return store.months()
    name = store.path(key, "1min", "x").name
    return sorted(p.name for p in (store.root / "1min").iterdir() if (p / name).exists())


def minutes_for(store, key, months) -> pd.DataFrame:
    """1-minute candles inside normal market hours."""
    parts = [d for d in (store.load(key, "1min", m) for m in months) if not d.empty]
    if not parts:
        return pd.DataFrame(columns=["ts", "open", "high", "low", "close", "volume", "date", "minute"])
    d = pd.concat(parts, ignore_index=True)
    d["date"], d["minute"] = d["ts"].dt.date, d["ts"].dt.hour * 60 + d["ts"].dt.minute
    return d[(d["minute"] >= OPEN) & (d["minute"] < CLOSE)]


def slots(m: pd.DataFrame, size: int) -> pd.DataFrame:
    """Groups 1-minute candles into blocks of `size` minutes, one row per day and block."""
    b = OPEN + (m["minute"] - OPEN) // size * size
    out = m.groupby(["date", b.rename("slot")]).agg(open=("open", "first"), high=("high", "max"), low=("low", "min"),
                                                    close=("close", "last"), volume=("volume", "sum")).reset_index()
    return out


def clock(slot: int) -> str:
    return f"{int(slot) // 60:02d}:{int(slot) % 60:02d}"


def intraday(store, key, day, size=5) -> pd.DataFrame:
    """One day in blocks, with the average price paid so far and the usual volume for each block."""
    month = pd.Period(day, "M")
    m = minutes_for(store, key, [str(month - 1), str(month)])
    today = m[m["date"] == day]
    if today.empty:
        return pd.DataFrame()
    s = slots(m, size)
    before = s[s["date"] < day]
    recent = sorted(before["date"].unique())[-USUAL_DAYS:]
    before = before[before["date"].isin(recent)]
    d = s[s["date"] == day].copy()
    # a block with no trades has no row, so divide by days, not by rows
    d["usual"] = d["slot"].map(before.groupby("slot")["volume"].sum() / len(recent)).fillna(0) if recent else np.nan
    typical = (today["high"] + today["low"] + today["close"]) / 3
    block = OPEN + (today["minute"] - OPEN) // size * size
    paid = (typical * today["volume"]).groupby(block).sum().cumsum() / today["volume"].groupby(block).sum().cumsum()
    d["average_paid"] = d["slot"].map(paid)
    d["time"] = d["slot"].map(clock)
    return d


def day_pattern(m: pd.DataFrame, size=15) -> pd.DataFrame:
    """Average share of the day's volume, and average price swing, in each block of the day."""
    s = slots(m, size)
    s["share"] = 100 * s["volume"] / s.groupby("date")["volume"].transform("sum")
    s["swing"] = 100 * (s["high"] - s["low"]) / s["open"]
    days = s["date"].nunique()
    g = s.groupby("slot").agg(share=("share", "sum"), swing=("swing", "sum")) / days
    g.index = g.index.map(clock)
    return g


def explain(r) -> str:
    """One plain sentence about a stock's day."""
    t = r["times_usual"]
    busy = ("far busier than usual" if t >= 3 else "busier than usual" if t >= 1.5 else "about as busy as usual" if t >= .7
            else "quieter than usual")
    way = "ended flat" if abs(r["change"]) < .05 else f"{'rose' if r['change'] > 0 else 'fell'} {abs(r['change']):.1f}%"
    return (f"{r['symbol']} {way} and was {busy}: {t:.1f} times its average volume. "
            f"Its price swung {r['swing']:.1f}% between the day's low and high.")


def last_months(months: list[str], n: int) -> list[str]:
    return months[-n:]


def back(day, days: int):
    return day - timedelta(days=days)
