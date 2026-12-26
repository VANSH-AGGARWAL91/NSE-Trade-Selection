"""Daily indicators. Every output row for day D uses data up to and including D;
callers shift by one session before using it for a decision on the next day."""
import numpy as np
import pandas as pd


def ema(s, n):
    return s.ewm(span=n, adjust=False, min_periods=n).mean()


def wilder(s, n):
    return s.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()


def rsi(close, n=14):
    d = close.diff()
    up, down = wilder(d.clip(lower=0), n), wilder(-d.clip(upper=0), n)
    return 100 - 100 / (1 + up / down.replace(0, np.nan))


def true_range(df):
    pc = df["close"].shift()
    return pd.concat([df["high"] - df["low"], (df["high"] - pc).abs(), (df["low"] - pc).abs()], axis=1).max(axis=1)


def adx(df, n=14):
    up, down = df["high"].diff(), -df["low"].diff()
    plus = wilder(up.where((up > down) & (up > 0), 0.0), n)
    minus = wilder(down.where((down > up) & (down > 0), 0.0), n)
    return wilder(100 * (plus - minus).abs() / (plus + minus).replace(0, np.nan), n)


def daily_features(df: pd.DataFrame) -> pd.DataFrame:
    """df: one instrument, ascending, with ts/open/high/low/close/volume."""
    c, tr = df["close"], true_range(df)
    out = pd.DataFrame({"ts": df["ts"], "close": c, "high": df["high"], "low": df["low"]})
    out["atr"] = tr.rolling(14).mean()
    out["atr_pct"] = 100 * out["atr"] / c
    rng = 100 * (df["high"] - df["low"]) / c.shift()
    out["range_forecast"] = (rng + rng.rolling(5).mean() + rng.rolling(22).mean()) / 3   # HAR horizons, equal weights
    out["traded_value_cr"] = (c * df["volume"] / 1e7).rolling(20).median()
    out["median_volume"] = df["volume"].rolling(20).median()
    out["ret"] = c.pct_change()
    e20, e50, e200 = ema(c, 20), ema(c, 50), ema(c, 200)
    out["ema20"], out["ema50"], out["ema200"] = e20, e50, e200
    slope = ((e20 - e20.shift(5)) / out["atr"]).clip(-2, 2) / 2
    slope50 = ((e50 - e50.shift(10)) / out["atr"]).clip(-2, 2) / 2
    high52, low52 = df["high"].rolling(250, min_periods=60).max(), df["low"].rolling(250, min_periods=60).min()
    place = 2 * (c - low52) / (high52 - low52).replace(0, np.nan) - 1
    out["daily_trend"] = (slope + slope50 + place) / 3
    out["high52"] = high52
    # Shown and tested, but not scored
    out["rsi"], out["adx"] = rsi(c), adx(df)
    macd = ema(c, 12) - ema(c, 26)
    out["macd_hist_atr"] = (macd - ema(macd, 9)) / out["atr"]
    out["roc10"] = c.pct_change(10)
    sd = c.rolling(20).std()
    out["bandwidth"] = 4 * sd / c.rolling(20).mean()
    mfv = ((2 * c - df["high"] - df["low"]) / (df["high"] - df["low"]).replace(0, np.nan)).fillna(0) * df["volume"]
    out["cmf"] = mfv.rolling(20).sum() / df["volume"].rolling(20).sum()
    out["obv_slope"] = (np.sign(c.diff()).fillna(0) * df["volume"]).rolling(10).sum() / df["volume"].rolling(10).sum()
    out["pivot"] = (df["high"] + df["low"] + c) / 3
    out["week_high"], out["week_low"] = df["high"].rolling(5).max(), df["low"].rolling(5).min()
    out["sessions"] = np.arange(1, len(df) + 1)
    return out
