"""Used when the price files are not on this machine, as on Streamlit Cloud.

Downloads recent history from Upstox when needed. Past candles need no token, so no secret is stored online.
Files go in a temporary folder named after the date, so each new day starts with fresh data.
"""
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from intraday_screener.data.provider import ProviderError
from intraday_screener.data.store import Store
from intraday_screener.data.upstox import Upstox

STOCKS = Path(__file__).with_name("stocks.csv")     # the 500 most traded stocks
DAYS = 550                                          # about 18 months of daily candles
MONTHS = 12                                         # how far back 1-minute candles can be opened


class OnlineStore(Store):
    online = True

    def __init__(self, provider=None, root=None):
        self.today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
        super().__init__(Path(root or tempfile.gettempdir()) / "market_activity" / str(self.today))
        self.provider = provider or Upstox(min_interval=0.14)      # about 430 requests a minute; Upstox allows 500

    def reference(self) -> pd.DataFrame:
        return pd.read_csv(STOCKS)

    def months(self) -> list[str]:
        return [str(pd.Period(self.today, "M") - k) for k in reversed(range(MONTHS))]

    def load(self, key, freq, period="") -> pd.DataFrame:
        if not self.path(key, freq, period).exists():
            if freq == "daily":
                d = self.provider.candles(key, "days", 1, self.today - timedelta(days=DAYS), self.today)
            else:
                p = pd.Period(period, "M")
                d = self.provider.candles(key, "minutes", 1, p.start_time.date(), min(p.end_time.date(), self.today))
            if d.empty:
                return d
            self.save(key, freq, period, d, "upstox")
        return super().load(key, freq, period)

    def fetch_daily(self) -> int:
        """Downloads every stock's daily candles. Returns how many failed; raises if Upstox cannot be reached."""
        keys = self.reference()["key"].tolist()
        self.load(keys[0], "daily")

        def one(key):
            try:
                self.load(key, "daily")
                return 0
            except ProviderError:
                return 1
        with ThreadPoolExecutor(8) as pool:
            return sum(pool.map(one, keys))
