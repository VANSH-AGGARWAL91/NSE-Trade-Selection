"""Indian intraday equity charges, as % of position value for one round trip."""


def charges_pct(c: dict, rupees: float) -> float:
    brokerage = 2 * min(c["brokerage_flat"], rupees * c["brokerage_pct"] / 100)
    exchange = 2 * rupees * c["exchange_pct"] / 100
    sebi = 2 * rupees * c["sebi_pct"] / 100
    gst = (brokerage + exchange + sebi) * c["gst_pct"] / 100
    total = brokerage + exchange + sebi + gst + rupees * (c["stt_sell_pct"] + c["stamp_buy_pct"]) / 100
    return 100 * total / rupees


def round_trip_pct(c: dict, rupees=None, slippage_multiple=1.0) -> float:
    return charges_pct(c, rupees or c["position_rupees"]) + 2 * slippage_multiple * c["slippage_pct_per_side"]
