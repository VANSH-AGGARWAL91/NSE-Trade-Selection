"""Upstox market-data client. Read-only: contains no order endpoints by design."""
import gzip
import json
import threading
import time
from urllib.parse import quote

import pandas as pd
import requests

from .provider import BAR_COLUMNS, IST, AuthError, DataProvider, InvalidInstrument, ProviderError

API = "https://api.upstox.com"
ASSETS = "https://assets.upstox.com/market-quote/instruments/exchange/"


class Upstox(DataProvider):
    name = "upstox"

    def __init__(self, token: str | None = None, min_interval: float = 1.0, session=None):
        self.token, self.min_interval = token, min_interval
        self.http = session or requests.Session()
        self.http.headers["Accept"] = "application/json"
        if token:
            self.http.headers["Authorization"] = f"Bearer {token}"
        self._next, self._lock = 0.0, threading.Lock()

    def _pace(self):
        with self._lock:
            now = time.monotonic()
            wait = max(0.0, self._next - now)
            self._next = max(now, self._next) + self.min_interval
        if wait:
            time.sleep(wait)

    def _get(self, path: str, params=None, tries: int = 6) -> dict:
        error = None
        for attempt in range(tries):
            self._pace()
            try:
                r = self.http.get(API + path, params=params, timeout=60)
            except requests.RequestException as exc:
                error = type(exc).__name__
            else:
                if r.status_code == 200:
                    return r.json()
                if r.status_code == 400 and "UDAPI100011" in r.text:
                    raise InvalidInstrument(path)
                if r.status_code == 401:
                    raise AuthError("Upstox rejected the token. Generate a new Analytics Token and put it in .env")
                if r.status_code != 429 and r.status_code < 500:
                    raise ProviderError(f"HTTP {r.status_code} for {path}: {r.text[:200]}")
                error = f"HTTP {r.status_code}"
            time.sleep(min(120, 5 * 2 ** attempt))
        raise ProviderError(f"{path} failed after {tries} tries: {error}")

    def _need_token(self):
        if not self.token:
            raise AuthError("Live data needs UPSTOX_ANALYTICS_TOKEN in the .env file (see README)")

    @staticmethod
    def _frame(payload: dict) -> pd.DataFrame:
        rows = (payload.get("data") or {}).get("candles") or []
        df = pd.DataFrame([r[:6] for r in rows], columns=BAR_COLUMNS)
        df["ts"] = pd.to_datetime(df["ts"], utc=True).dt.tz_convert(IST)
        return df.sort_values("ts", ignore_index=True)

    def _file(self, name: str) -> list[dict]:
        r = self.http.get(f"{ASSETS}{name}.json.gz", timeout=120, headers={"Authorization": None})
        r.raise_for_status()
        return json.loads(gzip.decompress(r.content))

    def instruments(self) -> pd.DataFrame:
        return pd.DataFrame([x for x in self._file("NSE") if x["segment"] in ("NSE_EQ", "NSE_INDEX")])

    def futures_underlyings(self) -> set[str]:
        return {x.get("underlying_symbol") for x in self._file("NSE")
                if x["segment"] == "NSE_FO" and x["instrument_type"] == "FUT"}

    def global_instruments(self) -> list[dict]:
        return self._file("global")

    def intraday_allowed(self) -> set[str]:
        return {x["isin"] for x in self._file("NSE_MIS") if x.get("isin")}

    def candles(self, key, unit, interval, start, end):
        return self._frame(self._get(f"/v3/historical-candle/{quote(key, safe='')}/{unit}/{interval}/{end}/{start}"))

    def today_candles(self, key, interval=1):
        self._need_token()
        return self._frame(self._get(f"/v3/historical-candle/intraday/{quote(key, safe='')}/minutes/{interval}"))

    def quotes(self, keys):
        self._need_token()
        rows = []
        for i in range(0, len(keys), 500):
            data = self._get("/v2/market-quote/quotes", {"instrument_key": ",".join(keys[i:i + 500])})["data"]
            for q in data.values():
                depth = q.get("depth") or {}
                bid = (depth.get("buy") or [{}])[0].get("price") or None
                ask = (depth.get("sell") or [{}])[0].get("price") or None
                rows.append({"key": q["instrument_token"], "ltp": q.get("last_price"), "bid": bid, "ask": ask,
                             "volume": q.get("volume"), "lower_circuit": q.get("lower_circuit_limit"),
                             "upper_circuit": q.get("upper_circuit_limit"), "quote_time": q.get("timestamp"),
                             "last_trade_time": q.get("last_trade_time")})
        return pd.DataFrame(rows, columns=["key", "ltp", "bid", "ask", "volume", "lower_circuit", "upper_circuit",
                                           "quote_time", "last_trade_time"])

    def sector(self, isin):
        self._need_token()
        return self._get(f"/v2/fundamentals/{isin}/profile")["data"].get("sector")

    def news(self, keys):
        self._need_token()
        out = []
        for i in range(0, len(keys), 30):
            data = self._get("/v2/news", {"category": "instrument_keys", "instrument_keys": ",".join(keys[i:i + 30])})
            for key, items in (data.get("data") or {}).items():
                out += [{**item, "instrument_key": key, "source": "upstox_news"} for item in items or []]
        return out
