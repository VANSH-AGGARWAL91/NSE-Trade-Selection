"""What happened after the decision. Used only for measurement, never for selection."""
import numpy as np


def outcome(mins, o, h, l, c, decision: int, end: int, atr: float, target=0.5, stop=0.25) -> dict | None:
    """Long-side and short-side results. Reference = open of the second bar after the decision."""
    a, b = np.searchsorted(mins, decision + 1), np.searchsorted(mins, end)
    if b - a < 30 or mins[a] > decision + 5 or not atr > 0:
        return None
    ref, hi, lo = float(o[a]), h[a:b], l[a:b]
    out = {"ref": ref, "move_atr": float((c[b - 1] - ref) / atr), "move_pct": float(100 * (c[b - 1] / ref - 1)),
           "up_atr": float((hi.max() - ref) / atr), "down_atr": float((ref - lo.min()) / atr),
           "range_atr": float((hi.max() - lo.min()) / atr),
           "range_pct": float(100 * (hi.max() - lo.min()) / ref)}
    first = lambda hit: int(np.argmax(hit)) if hit.any() else 10 ** 6
    # If target and stop fall in the same minute, count it as a stop: the cautious choice.
    out["clean_long"] = float(first(hi >= ref + target * atr) < first(lo <= ref - stop * atr))
    out["clean_short"] = float(first(lo <= ref - target * atr) < first(hi >= ref + stop * atr))
    r = np.diff(np.log(c[a:b]))
    out["realised_vol_pct"] = float(100 * np.sqrt((r ** 2).sum()))
    return out
