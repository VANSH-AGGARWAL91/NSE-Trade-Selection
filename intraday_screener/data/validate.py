"""Bar checks. Bad bars are reported, never repaired with invented prices."""
import pandas as pd


def clean(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    n = len(df)
    issues = {"duplicates": int(df["ts"].duplicated().sum())}
    df = df.drop_duplicates("ts", keep="last")
    prices = df[["open", "high", "low", "close"]]
    bad = (prices.isna().any(axis=1) | (prices <= 0).any(axis=1) | (df["high"] < prices.max(axis=1) - 1e-6)
           | (df["low"] > prices.min(axis=1) + 1e-6) | (df["volume"] < 0))
    issues["bad_bars"] = int(bad.sum())
    df = df[~bad].sort_values("ts", ignore_index=True)
    status = "empty" if n == 0 else "ok" if not any(issues.values()) else "cleaned"
    return df, {**issues, "rows": len(df), "status": status}


def session_gaps(day_bars: pd.DataFrame, start: str, end: str) -> int:
    """Number of missing 1-minute bars between start (inclusive) and end (exclusive)."""
    if day_bars.empty:
        return -1
    day = day_bars["ts"].iloc[0].normalize()
    want = pd.date_range(day + pd.Timedelta(start + ":00"), day + pd.Timedelta(end + ":00"), freq="1min", inclusive="left")
    return int((~want.isin(day_bars["ts"])).sum())
