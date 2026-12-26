"""Run: python -m streamlit run market_activity/app.py"""
import math
import sys
from pathlib import Path

import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from intraday_screener.data.provider import ProviderError  # noqa: E402
from market_activity import data  # noqa: E402

st.set_page_config("Market activity", layout="wide")
dark = st.context.theme.type == "dark"
BLUE, RED, ORANGE, GREY, GRID, PAPER = (("#338ced", "#eb6263", "#e76624", "#9c9c9c", "#333333", "#191919") if dark else
                                        ("#257de0", "#ec4647", "#f47230", "#666666", "#e6e6e6", "#ffffff"))
MARKET, STOCK, TIMES = "Whole market", "One stock", "Busiest times of day"
store = data.get_store()
online = data.is_online(store)


@st.cache_resource(max_entries=1, show_spinner="Preparing the data. The first time each day takes a minute or two.")
def load_daily(sig):
    return data.daily_table(store)


@st.cache_data(max_entries=50)
def load_intraday(key, day, sig):
    return data.intraday(store, key, day)


@st.cache_data(max_entries=50)
def load_pattern(key, months, sig):
    m = data.minutes_for(store, key, months)
    return data.day_pattern(m), m["date"].nunique()


def draw(fig, height, **kw):
    fig.update_layout(height=height, margin=dict(l=0, r=10, t=30, b=0), bargap=.25, hoverlabel_align="left",
                      legend=dict(orientation="h", y=1.02, yanchor="bottom", x=0))
    fig.update_xaxes(gridcolor=GRID, zerolinecolor=GREY)
    fig.update_yaxes(gridcolor=GRID, zerolinecolor=GREY)
    return st.plotly_chart(fig, width="stretch", **kw)


def open_stock(symbol):
    st.session_state.symbol, st.session_state.view = symbol, STOCK


def clicked_dot():
    points = st.session_state.map.selection.points
    if points:
        open_stock(points[0]["customdata"][0])


def clicked_row():
    rows = st.session_state.table.selection.rows
    if rows:
        open_stock(st.session_state.shown[rows[0]])


sig = data.signature(store)
try:
    daily = load_daily(sig)
except ProviderError as exc:
    st.error(f"Could not download prices from Upstox. Try again in a few minutes. Details: {exc}")
    st.stop()
dates = sorted(daily["date"].unique())

st.title("Market activity")
where = "for the 500 most traded stocks," if online else "stored on this computer"
st.caption(f"NSE prices from Upstox, {where} up to {dates[-1]:%d %b %Y}. This is history, not live prices, and not advice to buy or sell.")
st.session_state.setdefault("view", MARKET)
left, right = st.columns([2, 1], vertical_alignment="bottom")
view = left.segmented_control("What do you want to look at?", [MARKET, STOCK, TIMES], key="view", required=True)
if view != TIMES:
    picked = right.date_input("Day", st.session_state.get("chosen_day", dates[-1]), min_value=dates[0], max_value=dates[-1], format="DD/MM/YYYY")
    st.session_state.chosen_day = picked
    day = max(d for d in dates if d <= picked)
    if day != picked:
        st.info(f"The market was closed on {picked:%d %b %Y}. Showing {day:%d %b %Y}, the last trading day before it.")

if view == MARKET:
    size = st.select_slider("Hide stocks with less than this much money traded that day (₹ crore)", [1, 5, 10, 25, 50, 100, 250, 500],
                            st.session_state.get("chosen_size", 25))
    st.session_state.chosen_size = size
    d = data.on_day(daily, day, size)
    if d.empty:
        st.warning("No stocks match. Move the slider left, or pick a later day: each stock needs about two weeks of history first.")
        st.stop()
    up, down = int((d["change"] > 0).sum()), int((d["change"] < 0).sum())
    busy = int((d["times_usual"] >= 2).sum())
    c = st.columns(4)
    c[0].metric("Stocks that rose", f"{up} of {len(d)}")
    c[1].metric("Stocks that fell", f"{down} of {len(d)}")
    c[2].metric("Unusually busy stocks", busy, help="Traded at least twice their average volume of the previous 20 days.")
    c[3].metric("Money traded", f"₹{d['value_cr'].sum():,.0f} cr", help="Closing price times shares traded, for the stocks shown.")

    st.subheader("Which stocks stood out?")
    st.markdown("Each dot is a stock. **Higher** means busier than usual, **right** means the price rose, **left** means it fell. "
                "Bigger dots had more money traded. **Click a dot to open that stock.**")
    fig = go.Figure()
    for label, part, colour in (("Fell", d[d["change"] < 0], RED), ("Rose or flat", d[d["change"] >= 0], BLUE)):
        fig.add_scatter(x=part["change"], y=part["times_usual"].clip(lower=.1), mode="markers", name=label,
                        marker=dict(color=colour, size=(part["value_cr"] ** .5 / 2).clip(8, 34), opacity=.75, line=dict(color=PAPER, width=2)),
                        customdata=part[["symbol", "name", "value_cr"]].astype(object).to_numpy(),
                        hovertemplate="<b>%{customdata[0]}</b><br>%{customdata[1]}<br>Price: %{x:+.1f}%<br>Volume: %{y:.1f} times usual"
                                      "<br>Money traded: ₹%{customdata[2]:,.0f} cr<extra></extra>")
    for r in d.head(5).itertuples():
        fig.add_annotation(x=r.change, y=math.log10(r.times_usual), text=r.symbol, showarrow=False, yshift=20, font_color=GREY)
    fig.add_hline(1, line_dash="dot", line_color=GREY)
    fig.add_annotation(x=1, xref="paper", xanchor="right", y=0, yshift=10, text="usual volume", showarrow=False, font_color=GREY)  # y is log10(1)
    fig.update_xaxes(title="Price change on the day (%)")
    ticks = [.1, .2, .5, 1, 2, 5, 10, 20, 50, 100, 200, 500]
    fig.update_yaxes(title="Volume, times usual", type="log", tickvals=ticks, ticktext=[f"{t:g}x" for t in ticks])
    draw(fig, 480, key="map", on_select=clicked_dot, selection_mode="points")

    a, b = st.columns(2)
    with a:
        st.subheader("Most active stocks")
        order = st.radio("Sort by", ["Busiest compared with usual", "Most money traded", "Biggest rise", "Biggest fall"], horizontal=True)
        col, asc = {"Busiest compared with usual": ("times_usual", False), "Most money traded": ("value_cr", False),
                    "Biggest rise": ("change", False), "Biggest fall": ("change", True)}[order]
        t = d.sort_values(col, ascending=asc).head(25)
        st.session_state.shown = t["symbol"].tolist()
        st.caption("Tick the box beside a stock to open it.")
        st.dataframe(t[["symbol", "sector", "change", "times_usual", "value_cr"]], hide_index=True, width="stretch", height=430,
                     key="table", on_select=clicked_row, selection_mode="single-row",
                     column_config={"symbol": "Stock", "sector": "Sector", "change": st.column_config.NumberColumn("Price", format="%+.1f%%"),
                                    "times_usual": st.column_config.NumberColumn("Volume vs usual", format="%.1fx"),
                                    "value_cr": st.column_config.NumberColumn("Money traded (₹ cr)", format="%,.0f")})
    with b:
        st.subheader("Which sectors moved?")
        s = data.by_sector(d)
        if s.empty:
            st.info("Not enough stocks per sector at this setting. Move the slider left.")
        else:
            st.caption("The middle stock's price change in each sector with at least 4 stocks shown.")
            if len(s) > 16:
                s = s.iloc[[*range(8), *range(len(s) - 8, len(s))]]
                st.caption("Showing the 8 strongest and 8 weakest.")
            fig = go.Figure(go.Bar(x=s["change"], y=s.index.astype(str), orientation="h", text=[f"{v:+.1f}%" for v in s["change"]],
                                   textposition="outside", cliponaxis=False,
                                   marker=dict(color=[BLUE if v >= 0 else RED for v in s["change"]], cornerradius=4),
                                   customdata=s[["stocks", "times_usual"]], hovertemplate="<b>%{y}</b><br>Price: %{x:+.2f}%<br>"
                                   "Stocks: %{customdata[0]}<br>Volume: %{customdata[1]:.1f} times usual<extra></extra>"))
            pad = .25 * max(.4, s["change"].abs().max())
            fig.update_xaxes(range=[min(0, s["change"].min()) - pad, max(0, s["change"].max()) + pad], ticksuffix="%")
            fig.update_yaxes(autorange="reversed")
            draw(fig, 90 + 26 * len(s))
else:
    names = daily.drop_duplicates("symbol").set_index("symbol")[["name", "key", "sector"]].astype(str)
    options = sorted(names.index)
    if st.session_state.get("symbol") not in names.index:
        st.session_state.symbol = "RELIANCE" if "RELIANCE" in names.index else options[0]
    # a widget's value is dropped while its view is hidden, so the choice is kept separately
    symbol = st.selectbox("Stock (type to search)", options, index=options.index(st.session_state.symbol),
                          format_func=lambda s: f"{s}  |  {names.at[s, 'name']}")
    st.session_state.symbol = symbol
    key = names.at[symbol, "key"]
    mine = daily[daily["symbol"] == symbol].sort_values("date")

if view == STOCK:
    row = mine[mine["date"] == day]
    if row.empty:
        st.warning(f"{symbol} has no trades stored for {day:%d %b %Y}. It has data from {mine['date'].min():%d %b %Y} to {mine['date'].max():%d %b %Y}.")
        st.stop()
    r = row.iloc[0]
    if r[["change", "times_usual"]].notna().all():
        st.markdown(f"#### {data.explain(r)}")
    c = st.columns(4)
    fmt = lambda v, f: f.format(v) if v == v else "n/a"
    c[0].metric("Closing price", f"₹{r['close']:,.2f}", None if r["change"] != r["change"] else f"{r['change']:+.2f}%")
    c[1].metric("Volume vs usual", fmt(r["times_usual"], "{:.1f}x"), help="1x is the average of the previous 20 trading days.")
    c[2].metric("Day's swing", fmt(r["swing"], "{:.1f}%"), help="From the day's lowest price to its highest.")
    c[3].metric("Money traded", f"₹{r['value_cr']:,.1f} cr")

    st.subheader(f"Minute by minute on {day:%d %b %Y}")
    try:
        x = load_intraday(key, day, sig)
    except ProviderError as exc:
        st.warning(f"Could not download the 1-minute prices. Try again in a few minutes. Details: {exc}")
        x = data.pd.DataFrame()
    if x.empty:
        st.info("No 1-minute data for this stock on this day. The daily chart below still works." + (
            "" if online else " It is stored only for months when the stock traded enough."))
    else:
        style = st.radio("Price as", ["Line", "Candles"], horizontal=True)
        st.caption("Top: price in 5-minute steps. The orange line is the average price paid so far that day (VWAP). "
                   "Bottom: shares traded. Bars above the grey line were busier than usual for that time. "
                   "The chart stops at 15:30. The official closing price is set just after that, so it can differ a little.")
        fig = make_subplots(2, 1, shared_xaxes=True, row_heights=[.65, .35], vertical_spacing=.06)
        if style == "Line":
            fig.add_scatter(x=x["time"], y=x["close"], name="Price", line=dict(color=BLUE, width=2), hovertemplate="₹%{y:,.2f}", row=1, col=1)
        else:
            fig.add_candlestick(x=x["time"], open=x["open"], high=x["high"], low=x["low"], close=x["close"], name="Price (blue up, red down)",
                                increasing=dict(line_color=BLUE, fillcolor=BLUE), decreasing=dict(line_color=RED, fillcolor=RED), row=1, col=1)
        fig.add_scatter(x=x["time"], y=x["average_paid"], name="Average price paid", line=dict(color=ORANGE, width=2), hovertemplate="₹%{y:,.2f}", row=1, col=1)
        fig.add_bar(x=x["time"], y=x["volume"], name="Shares traded", marker=dict(color=BLUE, opacity=.6), hovertemplate="%{y:,.0f}", row=2, col=1)
        if x["usual"].notna().any():
            fig.add_scatter(x=x["time"], y=x["usual"], name="Usual for that time", line=dict(color=GREY, width=2), hovertemplate="%{y:,.0f}", row=2, col=1)
        fig.update_layout(hovermode="x unified", xaxis_rangeslider_visible=False)
        fig.update_xaxes(type="category", nticks=14)
        fig.update_yaxes(title="Price (₹)", row=1, col=1)
        fig.update_yaxes(title="Shares", rangemode="tozero", row=2, col=1)
        draw(fig, 560)
        with st.expander("See these numbers as a table"):
            st.dataframe(x[["time", "open", "high", "low", "close", "average_paid", "volume", "usual"]].round(2), hide_index=True, width="stretch")

    st.subheader("The bigger picture")
    span = st.segmented_control("Period up to that day", ["3 months", "1 year", "All"], default="1 year", required=True)
    h = mine[mine["date"] <= day]
    if span != "All":
        h = h[h["date"] >= data.back(day, 91 if span == "3 months" else 365)]
    fig = make_subplots(2, 1, shared_xaxes=True, row_heights=[.65, .35], vertical_spacing=.06)
    fig.add_scatter(x=h["date"], y=h["close"], name="Closing price", line=dict(color=BLUE, width=2), hovertemplate="₹%{y:,.2f}", row=1, col=1)
    fig.add_bar(x=h["date"], y=h["times_usual"], name="Volume, times usual", marker_color=BLUE, hovertemplate="%{y:.1f}x", row=2, col=1)
    fig.add_hline(1, line_dash="dot", line_color=GREY, row=2, col=1)
    fig.update_layout(hovermode="x unified", showlegend=False)
    fig.update_yaxes(title="Price (₹)", row=1, col=1)
    fig.update_yaxes(title="Volume vs usual", ticksuffix="x", row=2, col=1)
    draw(fig, 460)

if view == TIMES:
    months = data.minute_months(store, key)
    if not months:
        st.info("No 1-minute data for this stock, because it never traded enough. Try a larger company.")
        st.stop()
    n = st.segmented_control("Months of 1-minute data to use", [1, 3, 6, 12], default=3, required=True, format_func=lambda k: f"{k} month{'s' * (k > 1)}")
    use = tuple(data.last_months(months, n))
    try:
        p, days = load_pattern(key, use, sig)
    except ProviderError as exc:
        st.error(f"Could not download this stock's 1-minute prices. Try again in a few minutes. Details: {exc}")
        st.stop()
    if not days:
        st.info("No 1-minute data for this stock in these months.")
        st.stop()
    top, quiet = p["share"].idxmax(), p["share"].idxmin()
    st.markdown(f"#### {symbol} is usually busiest in the 15 minutes from {top}, with {p['share'].max():.0f}% of the day's shares. "
                f"It is quietest from {quiet}.")
    st.caption(f"Average of {days} trading days in the stored months {use[0]} to {use[-1]}. Past patterns can change.")
    if use[-1] < f"{dates[-1]:%Y-%m}":
        st.warning(f"This stock's 1-minute data stops in {use[-1]}, because it did not trade enough after that. The pattern may be out of date.")
    for col, title, unit in (("share", "When do people trade it?", "% of the day's shares"), ("swing", "When does the price move most?", "Average swing (%)")):
        st.subheader(title)
        fig = go.Figure(go.Bar(x=p.index, y=p[col], marker=dict(color=BLUE, cornerradius=4), hovertemplate="From %{x}: %{y:.2f}%<extra></extra>"))
        fig.update_xaxes(type="category", title="15 minutes starting at")
        fig.update_yaxes(title=unit, ticksuffix="%")
        draw(fig, 300)
    with st.expander("See these numbers as a table"):
        st.dataframe(p.round(2).rename_axis("from").rename(columns={"share": "% of day's shares", "swing": "average swing %"}), width="stretch")
