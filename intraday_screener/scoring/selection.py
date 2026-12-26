"""Turns scores into at most two picks, with a reason for each rejection."""
import pandas as pd


def quality_floor(day: pd.DataFrame, s: dict) -> pd.DataFrame:
    return day[(day["movement"] >= s["min_movement"]) & (day["rvol"] >= s["min_rvol"])]


def pick(day: pd.DataFrame, max_picks=2, min_score=None, corr=None, max_corr=0.6, market_trend=0, extra=0.10,
         diversify=True):
    """day needs: isin, sector, score, side (and direction when the counter-trend rule applies).
    corr: callable(isin_a, isin_b) -> correlation of market-adjusted daily returns, or None if unknown."""
    chosen, rejected = [], []
    if day.empty:
        return day, rejected
    ranked = day.sort_values(["score", "isin"], ascending=[False, True])
    floor = 0.5 * extra + ranked["direction"].abs().median() if "direction" in ranked and market_trend else None
    for idx, row in ranked.iterrows():
        if len(chosen) == max_picks:
            break
        if min_score is not None and not row["score"] >= min_score:
            rejected.append((row["isin"], "below minimum score"))
            break
        if floor is not None and row["side"] == -market_trend and abs(row["direction"]) < floor + extra:
            rejected.append((row["isin"], "direction too weak against the market trend"))
            continue
        if diversify and chosen:
            first = ranked.loc[chosen[0]]
            if row["sector"] == first["sector"] and row["sector"] != "Unclassified":
                rejected.append((row["isin"], f"same sector as the first pick ({row['sector']})"))
                continue
            rho = corr(first["isin"], row["isin"]) if corr else None
            if rho is not None and rho > max_corr:
                rejected.append((row["isin"], f"moves too closely with the first pick (correlation {rho:.2f})"))
                continue
        chosen.append(idx)
    return ranked.loc[chosen], rejected
