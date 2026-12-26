"""Which stocks are eligible on a given day, using only what was known before that day."""
import logging

import pandas as pd

from .provider import ProviderError

log = logging.getLogger("universe")
MANUAL_FILES = {"ind_nifty500list.csv": "NIFTY 500 members and industries", "sec_list.csv": "price bands and surveillance remarks"}

# Upstox labels one industry in several ways, and some labels are not industries at all
SAME_SECTOR = {
    "Agro Chemicals": "Agrochemicals", "Auto Ancillaries": "Auto Ancillary", "Automobiles": "Automobile", "Banks": "Bank",
    "Cables": "Cable", "Capital Goods - Electrical Equipment": "Electric Equipment", "Defence": "Aerospace & Defence",
    "Alcoholic Beverages": "Breweries", "Cement": "Construction Materials", "E-Commerce/App based Aggregator": "e-Commerce",
    "Finance": "NBFC", "Financial Services": "NBFC", "Investment": "NBFC", "Healthcare": "Healthcare Services",
    "Hotels & Restaurants": "Hotel", "IT-Software": "IT - Software", "Diamond, Gems and Jewellery": "Jewellery",
    "Infrastructure": "Construction", "Infrastructure Developers & Operators": "Construction", "Metals": "Metal",
    "Paints/Varnish": "Paints", "Power Generation & Distribution": "Power", "Steel": "Steel & Iron Products",
    "Stock/ Commodity Brokers": "Stock Broking", "Telecom-Service": "Telecommunication",
    "Telecom Equipment & Infra Services": "Telecommunication", "Textiles": "Textile",
    "Readymade Garments/Apparels": "Textile", "Castings": "Forgings", "Castings, Forgings & Fasteners": "Forgings",
    **dict.fromkeys(["DVR", "Trading", "Miscellaneous", "Diversified"], "Unclassified")}


def refresh_reference(store, provider) -> pd.DataFrame:
    """Today's lists. They are current-only: no free history exists, so the backtest cannot apply them to the past.

    NSE's site does not serve automated clients, so its two lists are read from store/manual/,
    where the user saves them from a browser. Without them the columns are marked unknown.
    """
    ins = provider.instruments()
    eq = ins[(ins["segment"] == "NSE_EQ") & ins["instrument_type"].isin(["EQ", "BE"])
             & ins["isin"].fillna("").str.startswith("INE")]
    ref = eq[["instrument_key", "trading_symbol", "name", "isin", "instrument_type", "tick_size", "security_type"]].copy()
    ref.columns = ["key", "symbol", "name", "isin", "series", "tick_size", "security_type"]
    ref["mis_allowed"] = ref["isin"].isin(provider.intraday_allowed())
    ref["has_futures"] = ref["symbol"].isin(provider.futures_underlyings())
    ref = ref.drop_duplicates("isin").reset_index(drop=True)
    manual = store.root / "manual"
    manual.mkdir(exist_ok=True)

    ref["sector"], ref["in_nifty500"] = "Unclassified", pd.NA
    sectors = store.root / "sectors.parquet"
    if sectors.exists():
        ref["sector"] = ref["isin"].map(pd.read_parquet(sectors).set_index("isin")["sector"]).replace(SAME_SECTOR).fillna("Unclassified")
    if (manual / "ind_nifty500list.csv").exists():
        n500 = pd.read_csv(manual / "ind_nifty500list.csv").drop_duplicates("ISIN Code").set_index("ISIN Code")
        ref["sector"] = ref["isin"].map(n500["Industry"]).fillna(ref["sector"])
        ref["in_nifty500"] = ref["isin"].isin(n500.index)
    ref["price_band"], ref["surveillance"] = float("nan"), "unknown"
    if (manual / "sec_list.csv").exists():
        s = pd.read_csv(manual / "sec_list.csv").drop_duplicates("Symbol").set_index("Symbol")
        ref["price_band"] = pd.to_numeric(ref["symbol"].map(s["Band"]), errors="coerce")
        ref["surveillance"] = ref["symbol"].map(s["Remarks"]).fillna("unknown").str.strip('" ')
    ref["as_of"] = pd.Timestamp.now(tz="Asia/Kolkata")
    ref.to_parquet(store.root / "reference.parquet")
    return ref


def fetch_sectors(store, provider, isins) -> int:
    """Sector for each stock from the Upstox company profile (needs the token). Cached."""
    path = store.root / "sectors.parquet"
    known = dict(pd.read_parquet(path)[["isin", "sector"]].values) if path.exists() else {}
    todo = [i for i in isins if i not in known]
    for n, isin in enumerate(todo, 1):
        try:
            known[isin] = provider.sector(isin) or "Unclassified"
        except ProviderError as exc:
            if "token" in str(exc).lower():
                raise
            log.warning("no sector for %s: %s", isin, exc)
        if n % 100 == 0 or n == len(todo):
            pd.DataFrame(known.items(), columns=["isin", "sector"]).to_parquet(path)
            log.info("sectors %d/%d", n, len(todo))
    return len(todo)


def load_reference(store) -> pd.DataFrame:
    return pd.read_parquet(store.root / "reference.parquet")


def eligible_mask(prev: pd.DataFrame, u: dict) -> pd.Series:
    """prev: features as of the PREVIOUS session (traded_value_cr, median_volume, close, atr_pct, sessions)."""
    return ((prev["traded_value_cr"] >= u["min_median_traded_value_cr"]) & (prev["median_volume"] >= u["min_median_volume"])
            & (prev["close"] >= u["min_price"]) & prev["atr_pct"].between(u["min_atr_pct"], u["max_atr_pct"])
            & (prev["sessions"] >= u["min_history_sessions"]))


def surveillance_block(ref: pd.DataFrame, u: dict) -> pd.Series:
    """Reason a stock is blocked today, or an empty string. Live scan only."""
    why = pd.Series("", index=ref.index)
    text = ref["surveillance"].str.upper()
    long_asm = text.str.contains(r"LTASM|LONG.?TERM|ASM.*\bLT\b", regex=True)
    why[ref["price_band"].le(u["min_price_band_pct"])] = "price band too tight"
    why[long_asm] = "long-term ASM"
    why[text.str.contains(r"\bGSM|\bESM", regex=True)] = "GSM or ESM surveillance"
    why[~ref["mis_allowed"]] = "not on the Upstox intraday list"
    why[ref["series"] != "EQ"] = "not in the EQ series"
    return why
