"""Daily report in the format from the brief. Measured, calculated and interpreted parts are kept apart."""
def _trend(x):
    return "Up" if x > .25 else "Down" if x < -.25 else "Sideways"


def markdown(r: dict) -> str:
    v, sec = r["validation"], list(r["sectors"].items())
    names = lambda items: ", ".join(f"{k} ({x:+.2f}%)" for k, x in items) or "not available"
    out = ["# INDIAN MARKET - DAILY INTRADAY STOCK SELECTION", "",
           f"**Date:** {r['date']} at {r['decision']} IST ({r['mode']})  ",
           f"**Validation status:** {v['text']}  ", f"**Market Regime:** {r['regime']}  ",
           f"**NIFTY Trend:** {_trend(r['nifty']['trend'])} (since open {r['nifty']['move_pct']:+.2f}%)  ",
           f"**BANK NIFTY Trend:** {_trend(r['bank_trend'])}  ", f"**India VIX:** {r['vix']:.2f} (close of {r['vix_as_of']})  ",
           f"**Market Breadth:** " + (f"{r['breadth_pct']:.0f}% of eligible stocks above VWAP  " if r["breadth_pct"] is not None else "not available  "),
           f"**Strongest Sectors:** {names(sec[:3])}  ", f"**Weakest Sectors:** {names(sec[::-1][:3])}", ""]
    if not r["picks"]:
        out += ["## NO TRADE CANDIDATES", "", "No stock passed every check today.", ""]
    else:
        out += ["## TOP TWO STOCKS" if len(r["picks"]) == 2 else "## ONE STOCK QUALIFIED", ""]
    for k, p in enumerate(r["picks"], 1):
        bias = p["bias"] + ("" if v["direction_passes"] else " (direction UNPROVEN)")
        out += [f"### STOCK {k}: {p['symbol']}", "", "**Measured data**", "", f"- Company: {p['company']}", f"- NSE Symbol: {p['symbol']}",
                f"- Sector: {p['sector']}", f"- Price at decision: {p['price']}",
                f"- Bid-ask spread: {p['spread_pct']}%" if p["spread_pct"] is not None else "- Bid-ask spread: not available",
                "- Key Technical Levels: " + ", ".join(f"{a} {b}" for a, b in p["levels"].items()), "", "**Calculated indicators**", "",
                f"- Composite Score: {p['score']} / 100 (movement {p['movement']}, direction {p['direction']:+})", f"- Directional Bias: {bias}",
                f"- Relative Strength: {p['relative_strength_atr']:+} ATR against market and sector",
                f"- VWAP: {p['vwap']}, price is {p['vwap_dist_atr']:+} ATR from it, VWAP {'rising' if p['vwap_rising'] else 'falling'}",
                f"- Relative Volume: {p['rvol']} times normal", f"- ATR: {p['atr']} ({p['atr_pct']}%)",
                f"- Momentum: opening drive {p['opening_drive']:+} (scale -1 to +1), daily RSI {p['rsi_daily']}, ADX {p['adx_daily']}", "",
                "**Interpretation (rule-generated)**", "", f"- Why Selected: {'; '.join(p['why'])}", f"- Main Risks: {'; '.join(p['risks'])}",
                "- News Catalyst: " + ("; ".join(f"{n['title']} ({n['published']}, {n['source']}; tags: {', '.join(n['tags']) or 'none'})" for n in p["news"])
                                       or "none found"), ""]
    out += ["## OTHER OBSERVATIONS", "", f"- Eligible stocks: {r['eligible']}. Ranked: {r['ranked']}."]
    out += [f"- Rejected {s}: {w}" for s, w in r["rejections"][:10]] + [f"- Removed before ranking, {k}: {n}" for k, n in r["rejected_counts"].items()]
    out += [f"- Data warning: {w}" for w in r["warnings"]] or ["- Data warnings: none"]
    conf = "Moderate" if v["direction_passes"] else "Low for direction" if v["movement_passes"] else "Low: not validated"
    out += [f"- Confidence in this screening: {conf}. {v['text']}.", f"- Data until: {r['data_until']}. Source: Upstox. Created {r['created_at']}.", "",
            "This is a stock screen, not an order instruction or investment advice."]
    return "\n".join(out)


def save(r: dict, folder) -> str:
    import json
    name = f"{r['date']}_{r['decision'].replace(':', '')}" + ("_replay" if r["mode"] == "REPLAY" else "")
    (folder / f"{name}.md").write_text(markdown(r), encoding="utf-8")
    (folder / f"{name}.json").write_text(json.dumps(r, indent=1, default=str), encoding="utf-8")
    return str(folder / f"{name}.md")
