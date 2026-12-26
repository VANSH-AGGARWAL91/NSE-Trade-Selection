"""Command line. Run: python -m intraday_screener <command>"""
import argparse
import logging
from datetime import date, timedelta
from logging.handlers import RotatingFileHandler
from pathlib import Path

from . import config


def setup_logging():
    folder = Path(__file__).parent / "logs"
    folder.mkdir(exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s",
                        handlers=[RotatingFileHandler(folder / "screener.log", maxBytes=5_000_000, backupCount=3,
                                                      encoding="utf-8"), logging.StreamHandler()])


def context():
    from .data.store import Store
    from .data.upstox import Upstox
    cfg = config.load()
    return cfg, Store(cfg["paths"]["store"]), Upstox(config.token(), cfg["data"]["min_seconds_between_requests"])


def cmd_download_daily(args):
    from .data import download, universe
    cfg, store, up = context()
    ref = universe.refresh_reference(store, up)
    keys = download.index_keys(download.INDICES + download.SECTOR_INDICES) + ref["key"].tolist()
    end = date.today() - timedelta(days=1)
    download.daily(up, store, keys, date.fromisoformat(cfg["data"]["daily_history_start"]), end, args.refresh)


def cmd_download_minutes(args):
    from .backtesting import panel
    from .data import download, universe
    cfg, store, up = context()
    ref = universe.load_reference(store)
    daily = panel.daily_table(store, ref, cfg)
    calendar = sorted(store.load(panel.NIFTY, "daily")["ts"].dt.date)
    elig = panel.eligibility(daily, cfg["universe"], calendar)
    start = cfg["data"]["minute_history_start"][:7]
    want = panel.wanted_minutes(elig, ref, start)
    for month in want:
        want[month] |= set(download.index_keys(download.INDICES))
    print({m: len(k) for m, k in sorted(want.items())}, "total", sum(map(len, want.values())))
    if not args.dry_run:
        download.minute(up, store, want, date.today() - timedelta(days=1))


def cmd_panel(args):
    from .backtesting import panel
    cfg, store, _ = context()
    p = panel.build(store, cfg, args.open_holdout)
    print(p.groupby("decision").agg(rows=("isin", "size"), days=("date", "nunique"), first=("date", "min"), last=("date", "max")))


def cmd_backtest(args):
    from .backtesting import walkforward
    cfg, store, _ = context()
    print(walkforward.text(walkforward.run(store, cfg, not args.no_ml)))


def cmd_prepare(args):
    """Evening update: refreshes lists, daily candles and recent minutes, then scores past picks."""
    import pandas as pd
    from .backtesting import panel
    from .data import download, universe
    from .stock_scanner import scan
    cfg, store, up = context()
    old = store.root / "reference.parquet"
    ref = universe.refresh_reference(store, up)
    now = pd.Timestamp.now(tz="Asia/Kolkata")
    end = now.date() if now.hour >= 18 else now.date() - timedelta(days=1)
    start = date.fromisoformat(cfg["data"]["daily_history_start"])
    keys = ref["key"].tolist()
    if not args.full:       # stocks far too small to qualify are refreshed only with --full
        def active(key):
            d = store.load(key, "daily").tail(30)
            return len(d) < 30 or (d["close"] * d["volume"]).median() / 1e7 >= cfg["universe"]["min_median_traded_value_cr"] / 5
        keys = [k for k in keys if active(k)]
    download.daily(up, store, download.index_keys(download.INDICES + download.SECTOR_INDICES) + keys, start, end, refresh=True)
    daily = panel.daily_table(store, ref, cfg)
    last = daily["date"].max()
    ok = set(daily[(daily["date"] == last) & universe.eligible_mask(daily, cfg["universe"])]["isin"])
    held = set(store.query("SELECT DISTINCT isin FROM selections")["isin"])
    k = set(ref[ref["isin"].isin(ok | held)]["key"]) | set(download.index_keys(download.INDICES))
    m = pd.Period(last, "M")
    download.minute(up, store, {str(m - 1): k, str(m): k}, end)
    print(f"Ready. Data until {last}, {len(ok)} eligible stocks, {scan.score_history(cfg, store)} past picks scored.")


def cmd_sectors(args):
    from .backtesting import panel
    from .data import universe
    cfg, store, up = context()
    up.min_interval = cfg["data"]["live_seconds_between_requests"]  # about 1,100 requests in all, under the 2,000 limit
    ref = universe.load_reference(store)
    d = panel.daily_table(store, ref, cfg)
    universe.fetch_sectors(store, up, sorted(set(d[universe.eligible_mask(d, cfg["universe"])]["isin"])))
    print(universe.refresh_reference(store, up)["sector"].value_counts().head(25))


def cmd_premarket(args):
    from .market_analysis import premarket
    cfg, store, up = context()
    text = premarket.run(cfg, store, up)
    (cfg["paths"]["reports"] / f"{date.today()}_premarket.md").write_text(text, encoding="utf-8")
    print(text)


def cmd_scan(args):
    from .reports import daily
    from .stock_scanner import scan
    cfg, store, up = context()
    up.min_interval = cfg["data"]["live_seconds_between_requests"]
    try:
        r = scan.run(cfg, store, up, args.at or cfg["session"]["decision"], args.replay and date.fromisoformat(args.replay))
    except scan.DataProblem as exc:
        print(f"NO SELECTION: {exc}")
        return 2
    path = daily.save(r, cfg["paths"]["reports"])
    print(daily.markdown(r), f"\nSaved to {path}")


def cmd_recheck(args):
    from .stock_scanner import scan
    cfg, store, up = context()
    for r in scan.recheck(cfg, store, up, args.at) or [{"symbol": "No picks today", "status": ""}]:
        print(r["symbol"], r["status"])


def cmd_check(args):
    """Is the token working? Never prints it."""
    cfg, store, up = context()
    print("Token found in .env" if up.token else "No token in .env")
    if up.token:
        q = up.quotes(["NSE_INDEX|Nifty 50"])
        print(f"Live data works. NIFTY 50 last price {q['ltp'].iloc[0]} at {q['quote_time'].iloc[0]}")


def main(argv=None):
    p = argparse.ArgumentParser(prog="intraday_screener")
    sub = p.add_subparsers(required=True)
    s = sub.add_parser("download-daily", help="daily candles for all NSE equities")
    s.add_argument("--refresh", action="store_true")
    s.set_defaults(func=cmd_download_daily)
    s = sub.add_parser("download-minutes", help="1-minute candles for every month a stock was eligible (hours; resumable)")
    s.add_argument("--dry-run", action="store_true")
    s.set_defaults(func=cmd_download_minutes)
    s = sub.add_parser("panel", help="build the research panel from stored candles")
    s.add_argument("--open-holdout", action="store_true", help="reveal 2026 outcomes: do this ONCE, at the end")
    s.set_defaults(func=cmd_panel)
    s = sub.add_parser("backtest", help="walk-forward validation on the panel")
    s.add_argument("--no-ml", action="store_true")
    s.set_defaults(func=cmd_backtest)
    s = sub.add_parser("prepare", help="evening update, run after 18:00 or before the open")
    s.add_argument("--full", action="store_true", help="refresh every stock, not just active ones")
    s.set_defaults(func=cmd_prepare)
    sub.add_parser("sectors", help="fetch sectors from Upstox (once; needs the token)").set_defaults(func=cmd_sectors)
    sub.add_parser("premarket", help="global cues and watchlist").set_defaults(func=cmd_premarket)
    s = sub.add_parser("scan", help="today's top two")
    s.add_argument("--at", help="decision time, for example 09:30")
    s.add_argument("--replay", help="past date YYYY-MM-DD, from stored candles")
    s.set_defaults(func=cmd_scan)
    s = sub.add_parser("recheck", help="are today's picks still valid?")
    s.add_argument("--at", required=True)
    s.set_defaults(func=cmd_recheck)
    sub.add_parser("check", help="test the token").set_defaults(func=cmd_check)
    args = p.parse_args(argv)
    setup_logging()
    from .data.provider import AuthError
    try:
        return args.func(args)
    except AuthError as exc:
        print(f"TOKEN PROBLEM: {exc}")
        return 3
