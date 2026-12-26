"""Before the open: previous session, global cues and a watchlist. A hypothesis, never a confirmed pick."""
from datetime import timedelta

import pandas as pd

from ..backtesting import panel as P
from ..data import universe as U
from ..data.download import SECTOR_INDICES, index_keys
from ..data.provider import ProviderError
from . import regime as R


def run(cfg, store, provider) -> str:
    today = pd.Timestamp.now(tz="Asia/Kolkata")
    ref = U.load_reference(store)
    nifty = store.load(P.NIFTY, "daily")
    last = nifty["ts"].dt.date.max()
    reg = R.regime_table(nifty, store.load(P.BANK, "daily"), store.load(P.VIX, "daily")).loc[last]
    lines = [f"# PRE-MARKET WATCHLIST (hypothesis only) - {today:%d %b %Y %H:%M} IST", "",
             f"Previous session: {last} | Regime: {R.label(reg, today.date())} | India VIX: {reg['vix']:.2f}", "", "## Global cues (latest daily bar)", ""]
    for g in provider.global_instruments():
        try:
            d = provider.candles(g["instrument_key"], "days", 1, today.date() - timedelta(days=12), today.date())
            if len(d) > 1:
                lines.append(f"- {g['name']}: {100 * (d['close'].iloc[-1] / d['close'].iloc[-2] - 1):+.2f}% (bar dated {d['ts'].iloc[-1]:%d %b})")
        except ProviderError as exc:
            lines.append(f"- {g['name']}: unavailable ({type(exc).__name__})")
    lines += ["", "## Sector indices, previous session", ""]
    sec = {}
    for k in index_keys(SECTOR_INDICES):
        d = store.load(k, "daily")
        if len(d) > 1 and d["ts"].iloc[-1].date() == last:
            sec[k.split("|")[1]] = 100 * (d["close"].iloc[-1] / d["close"].iloc[-2] - 1)
    lines += [f"- {k}: {v:+.2f}%" for k, v in sorted(sec.items(), key=lambda x: -x[1])]
    daily = P.daily_table(store, ref, cfg)
    e = daily[(daily["date"] == last) & U.eligible_mask(daily, cfg["universe"])].merge(ref, on="isin")
    e = e[U.surveillance_block(e, cfg["universe"]) == ""].copy()
    e["gap_atr"] = float("nan")
    if provider.token:
        q = provider.quotes(e["key"].tolist()).set_index("key")
        fresh = pd.to_datetime(q["quote_time"], utc=True).dt.tz_convert("Asia/Kolkata").dt.date == today.date()
        e["gap_atr"] = (e["key"].map(q["ltp"].where(fresh)) - e["close"]) / e["atr"]
        e["rank_by"], title = e["gap_atr"].abs(), "largest pre-open gaps, in ATR"
    if e["gap_atr"].isna().all():
        e["rank_by"], title = e["resid"].abs() / e["atr_pct"], "largest market-adjusted moves in the previous session"
    lines += ["", f"## Watchlist: {title}", ""]
    for r in e.nlargest(15, "rank_by").itertuples():
        gap = f", gap {r.gap_atr:+.2f} ATR" if pd.notna(r.gap_atr) else ""
        lines.append(f"- {r.symbol} ({r.sector}): previous move {100 * r.ret:+.1f}%, ATR {r.atr_pct:.1f}%{gap}")
    return "\n".join(lines)
