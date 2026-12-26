"""Local storage: Parquet for candles, SQLite for the manifest, selections and trial log."""
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from .provider import IST
from .validate import clean

SCHEMA = """
CREATE TABLE IF NOT EXISTS manifest(key TEXT, freq TEXT, period TEXT, source TEXT, fetched_at TEXT, timezone TEXT,
  rows INT, duplicates INT, bad_bars INT, status TEXT, PRIMARY KEY(key, freq, period));
CREATE TABLE IF NOT EXISTS selections(run_id TEXT, date TEXT, decision TEXT, rank INT, symbol TEXT, isin TEXT,
  score REAL, bias TEXT, payload TEXT, created_at TEXT, PRIMARY KEY(date, decision, rank));
CREATE TABLE IF NOT EXISTS outcomes(date TEXT, decision TEXT, rank INT, payload TEXT, PRIMARY KEY(date, decision, rank));
CREATE TABLE IF NOT EXISTS trials(id INTEGER PRIMARY KEY, created_at TEXT, name TEXT, params TEXT, metric REAL);
CREATE TABLE IF NOT EXISTS news(id TEXT PRIMARY KEY, isin TEXT, published_at TEXT, seen_at TEXT, payload TEXT);
CREATE TABLE IF NOT EXISTS spreads(ts TEXT, isin TEXT, spread_pct REAL, PRIMARY KEY(ts, isin));
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def fname(key: str) -> str:
    return key.replace("|", "_").replace(" ", "-") + ".parquet"


class Store:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        with closing(self.db()) as db, db:
            db.executescript(SCHEMA)

    def db(self):
        con = sqlite3.connect(self.root / "screener.db", timeout=60)
        con.execute("PRAGMA journal_mode=WAL")
        return con

    def path(self, key, freq, period) -> Path:
        return self.root / freq / period / fname(key) if freq == "1min" else self.root / freq / fname(key)

    def save(self, key, freq, period, df, source) -> dict:
        df, info = clean(df)
        path = self.path(key, freq, period)
        path.parent.mkdir(parents=True, exist_ok=True)
        meta = {"source": source, "timezone": IST, "frequency": freq, "validation": info["status"], "fetched_at": now()}
        table = pa.Table.from_pandas(df, preserve_index=False)
        table = table.replace_schema_metadata({**(table.schema.metadata or {}), **{k: v.encode() for k, v in meta.items()}})
        tmp = path.with_suffix(".tmp")
        pq.write_table(table, tmp, compression="zstd")
        tmp.replace(path)
        self.record(key, freq, period, source, info)
        return info

    def record(self, key, freq, period, source, info):
        with closing(self.db()) as db, db:
            db.execute("INSERT OR REPLACE INTO manifest VALUES(?,?,?,?,?,?,?,?,?,?)",
                       (key, freq, period, source, now(), IST, info.get("rows", 0), info.get("duplicates", 0),
                        info.get("bad_bars", 0), info["status"]))

    def done(self, freq) -> set[tuple[str, str]]:
        with closing(self.db()) as db:
            return set(db.execute("SELECT key, period FROM manifest WHERE freq=?", (freq,)))

    def complete_months(self) -> set[tuple[str, str]]:
        """Minute files fetched after their month ended. A part-month file is fetched again."""
        with closing(self.db()) as db:
            rows = db.execute("SELECT key, period, substr(fetched_at,1,10) FROM manifest WHERE freq='1min'").fetchall()
        return {(k, p) for k, p, day in rows if day > str(pd.Period(p, "M").end_time.date())}

    def load(self, key, freq, period="") -> pd.DataFrame:
        path = self.path(key, freq, period)
        return pd.read_parquet(path) if path.exists() else pd.DataFrame(
            columns=["ts", "open", "high", "low", "close", "volume"])

    def query(self, sql, params=()) -> pd.DataFrame:
        with closing(self.db()) as db:
            return pd.read_sql_query(sql, db, params=params)
