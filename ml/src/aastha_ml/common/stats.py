"""Shares with their uncertainty. Standard library only, because pilot/pilot.py also runs without the package."""
from __future__ import annotations

import math


def share(k: int, n: int) -> dict:
    """k of n with the 95% interval of Wilson, which also works for few cases."""
    if not n:
        return {"count": 0, "of": 0, "share": None, "low": None, "high": None}
    z, p = 1.96, k / n
    mid, half, base = p + z * z / (2 * n), z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)), 1 + z * z / n
    return {"count": k, "of": n, "share": round(p, 4), "low": round(max(0.0, (mid - half) / base), 4), "high": round(min(1.0, (mid + half) / base), 4)}


def accuracy(results: list[tuple[str, str]]) -> dict:
    """results: (genuine or faulty, risk level)."""
    faulty, genuine = ([level for truth, level in results if truth == t] for t in ("faulty", "genuine"))
    return {"faulty_not_low": share(sum(x != "low_concern" for x in faulty), len(faulty)),
            "faulty_missed_as_low": share(faulty.count("low_concern"), len(faulty)),
            "genuine_flagged_high": share(genuine.count("high_concern"), len(genuine)),
            "genuine_low": share(genuine.count("low_concern"), len(genuine))}
