"""Run: python -m streamlit run intraday_screener/reports/dashboard.py"""
import json
import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from intraday_screener import config  # noqa: E402
from intraday_screener.backtesting.walkforward import cost_lines  # noqa: E402
from intraday_screener.data.store import Store  # noqa: E402
from intraday_screener.reports.daily import _trend, markdown  # noqa: E402

st.set_page_config("Intraday stock selection", layout="wide")
cfg = config.load()
store = Store(cfg["paths"]["store"])
dark = st.context.theme.type == "dark"
BLUE, RED, GREY = ("#338ced", "#eb6263", "#9c9c9c") if dark else ("#257de0", "#ec4647", "#666666")


def bars(labels, values, unit, signed=False, errors=None, line=None):
    colour = [RED if signed and v < 0 else BLUE for v in values]
    fig = go.Figure(go.Bar(x=values, y=labels, orientation="h", marker=dict(color=colour, cornerradius=4), text=[f"{v:.2f}" for v in values],
                           textposition="outside" if errors is None else "none", hovertemplate="%{y}: %{x:.2f} " + unit + "<extra></extra>",
                           error_x=errors and dict(type="data", symmetric=False, array=errors[1], arrayminus=errors[0], color=GREY, thickness=1.5)))
    if line is not None:
        fig.add_vline(line[0], line_dash="dot", line_color=GREY)
        fig.add_annotation(x=line[0], y=1, yref="paper", yanchor="bottom", text=line[1], showarrow=False, font_color=GREY)
    fig.update_layout(height=70 + 30 * len(labels), margin=dict(l=0, r=50, t=28, b=0), bargap=.35, xaxis=dict(title=unit, zeroline=True),
                      yaxis=dict(autorange="reversed"))
    st.plotly_chart(fig, width="stretch")


NAMES = {"two_part": "Two-part score", "eight_factor": "Eight-factor score", "top_rvol": "Highest volume only", "top_gap": "Biggest gap only",
         "top_open_return": "Biggest opening move only", "random": "Random", "two_part_gated": "Two-part, minimum score", "two_part_0920": "Two-part at 09:20",
         "two_part_0945": "Two-part at 09:45", "logistic": "Machine learning: logistic", "xgboost": "Machine learning: XGBoost"}

st.title("Intraday stock selection")
files = sorted(cfg["paths"]["reports"].glob("*.json"), reverse=True)
today, perf, history, health = st.tabs(["Selection", "Validation", "Past selections", "Data status"])

with today:
    if not files:
        st.info("No scan yet. Run `python -m intraday_screener scan` after 09:30 on a trading day.")
    else:
        choice = st.selectbox("Report", files, format_func=lambda p: p.stem.replace("_", "  "))
        r = json.loads(choice.read_text(encoding="utf-8"))
        v, now = r["validation"], pd.Timestamp.now(tz="Asia/Kolkata")
        when = f"{pd.Timestamp(r['date']):%A %d %B %Y}, using prices up to {r['decision']}"
        if r["date"] == str(now.date()) and r["mode"] == "LIVE":
            st.success(f"**Today's selection:** {when}." + (" The market has now closed." if now.hour * 60 + now.minute >= 930 else ""))
        else:
            st.error(f"**Not today's selection.** This is for {when}. For today's, run `today_picks.bat` after 09:30 on a trading day.")
        (st.success if v["direction_passes"] else st.warning)(f"Validation: {v['text']}")
        if r["mode"] == "REPLAY":
            st.info("This is a replay of a past date, not a live scan.")
        c = st.columns(5)
        c[0].metric("NIFTY since open", f"{r['nifty']['move_pct']:+.2f}%", _trend(r["nifty"]["trend"]) + " trend", delta_color="off", delta_arrow="off")
        c[1].metric("BANK NIFTY trend", _trend(r["bank_trend"]))
        c[2].metric("India VIX", f"{r['vix']:.2f}")
        c[3].metric("Above VWAP", f"{r['breadth_pct']:.0f}%" if r["breadth_pct"] is not None else "n/a")
        c[4].metric("Stocks ranked", r["ranked"])
        st.markdown(f"**Market regime:** {r['regime']}")
        if not r["picks"]:
            st.subheader("No trade candidates")
        for col, p in zip(st.columns(max(1, len(r["picks"]))), r["picks"]):
            with col.container(border=True):
                st.subheader(p["symbol"])
                st.caption(f"{p['company']} | {p['sector']}")
                m = st.columns(3)
                m[0].metric("Score", p["score"])
                m[1].metric("Bias", p["bias"], None if v["direction_passes"] else "unproven", delta_color="off", delta_arrow="off")
                m[2].metric("Relative volume", f"{p['rvol']}x")
                st.markdown("**Why:** " + "; ".join(p["why"]) + "\n\n**Risks:** " + "; ".join(p["risks"]))
                for n in p["news"]:
                    st.markdown(f"- [{n['title']}]({n['link']}) ({n['published']})")
                st.dataframe(pd.DataFrame(p["levels"].items(), columns=["Level", "Price"]), hide_index=True, width="stretch")
        if r["sectors"]:
            st.subheader("Sector move since open")
            bars(list(r["sectors"]), list(r["sectors"].values()), "%", signed=True)
        st.subheader("Full ranking (top 50)")
        st.dataframe(pd.DataFrame(r["table"]), hide_index=True, width="stretch")
        for w in r["warnings"]:
            st.warning(w)
        st.download_button("Download report", markdown(r), choice.stem + ".md")

with perf:
    path = store.root / "results.json"
    if not path.exists():
        st.info("No backtest yet. See the README for the steps.")
    else:
        b = json.loads(path.read_text(encoding="utf-8"))
        st.subheader(b["verdict"]["text"])
        st.caption(f"Walk-forward test {b['period'][0]} to {b['period'][1]}. {b['holdout']}. Delisted companies are missing from the data, "
                   "which can flatter results.")
        res = {NAMES.get(k, k): x for k, x in b["results"].items()}
        for line in cost_lines(b):
            st.markdown("- " + line)
        cl = [100 * x["clean"][0] for x in res.values()]
        st.markdown("**Clean Move Rate**: reached +0.5 ATR before -0.25 ATR, with 95% intervals")
        bars(list(res), cl, "% of picks", errors=([a - 100 * x["clean"][1] for a, x in zip(cl, res.values())],
                                                  [100 * x["clean"][2] - a for a, x in zip(cl, res.values())]), line=(33.3, "no skill, at most"))
        show = lambda items: pd.DataFrame([{"": k, "picks": x["picks"], "clean %": 100 * x["clean"][0], "right direction %": 100 * x["right_way"][0],
                "later range %": x["range_pct"], "best move (ATR)": x["mfe_atr"], "worst move (ATR)": x["mae_atr"],
                "net move %": x["net_move_pct"][0], "net low": x["net_move_pct"][1], "net high": x["net_move_pct"][2]} for k, x in items]).round(2)
        st.dataframe(show(res.items()), hide_index=True, width="stretch")
        st.markdown("**First pick against second pick**")
        st.dataframe(show((f"Rank {k}", x) for k, x in b["by_rank"].items()), hide_index=True, width="stretch")
        st.markdown("**By market regime**")
        st.dataframe(pd.DataFrame([{"regime": k, "picks": x["picks"], "clean %": 100 * x["clean"][0], "low": 100 * x["clean"][1],
                                    "high": 100 * x["clean"][2]} for k, x in b["by_regime"].items()]).round(1), hide_index=True, width="stretch")
        st.markdown("**Does each indicator predict anything?** Rank correlation with what happened later; |t| above 3 is a sensible bar")
        st.dataframe(pd.DataFrame(b["features"]).round(3), hide_index=True, width="stretch")

with history:
    h = store.query("SELECT s.date, s.decision, s.rank, s.symbol, s.bias, s.score, o.payload FROM selections s LEFT JOIN outcomes o "
                    "USING(date, decision, rank) ORDER BY s.date DESC, s.rank")
    if h.empty:
        st.info("Live selections will appear here with their outcomes.")
    else:
        o = h.pop("payload").map(lambda x: json.loads(x) if x else {})
        h["clean move"] = o.map(lambda x: {1: "yes", 0: "no"}.get(x.get("clean"), "pending"))
        h["move % (chosen side)"] = o.map(lambda x: x.get("signed_move_pct"))
        done = h[h["clean move"] != "pending"]
        a, b_ = st.columns(2)
        a.metric("Scored live picks", len(done))
        b_.metric("Clean Move Rate", f"{100 * (done['clean move'] == 'yes').mean():.0f}%" if len(done) >= 30 else "needs 30 picks")
        st.dataframe(h.round(2), hide_index=True, width="stretch")

with health:
    st.metric("Upstox token", "found" if config.token() else "missing")
    st.markdown("Run `python -m intraday_screener check` to test it.")
    st.dataframe(store.query("SELECT freq AS frequency, status, source, timezone, COUNT(*) AS files, SUM(rows) AS candles, SUM(duplicates) AS duplicates, "
                             "SUM(bad_bars) AS bad, MAX(fetched_at) AS last_update_utc FROM manifest GROUP BY freq, status"), hide_index=True, width="stretch")
