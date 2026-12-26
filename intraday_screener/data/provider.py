"""Provider interface. Swap brokers by implementing this class."""
from abc import ABC, abstractmethod
from datetime import date

import pandas as pd

IST = "Asia/Kolkata"
BAR_COLUMNS = ["ts", "open", "high", "low", "close", "volume"]


class ProviderError(RuntimeError):
    pass


class InvalidInstrument(ProviderError):
    pass


class AuthError(ProviderError):
    pass


class DataProvider(ABC):
    name: str

    @abstractmethod
    def instruments(self) -> pd.DataFrame: ...

    @abstractmethod
    def candles(self, key: str, unit: str, interval: int, start: date, end: date) -> pd.DataFrame:
        """Completed candles; ts is the START of the bar, tz-aware IST, ascending."""

    @abstractmethod
    def today_candles(self, key: str, interval: int = 1) -> pd.DataFrame: ...

    @abstractmethod
    def quotes(self, keys: list[str]) -> pd.DataFrame:
        """Live quote with bid, ask and timestamp."""

    @abstractmethod
    def news(self, keys: list[str]) -> list[dict]: ...
