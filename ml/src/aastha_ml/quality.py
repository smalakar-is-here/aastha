"""How good is the service on real campaigns, and does anything look wrong?

report()  compares the results with what the verifiers found out (POST /v1/cases/{id}/decision)
alarms()  things a person should look at: sudden changes, missed faults, jobs that do not get done
"""
from __future__ import annotations

import math
from collections import Counter
from collections.abc import Callable

from .case_linking.desk import Desk, now

ENOUGH = 50          # genuine and faulty campaigns that are needed before the numbers mean much
UNREAD = {"DOC_UNREADABLE", "NOTHING_FOUND_IN_DOCS"}
RECENT_DAYS, BEFORE_DAYS, MIN_RECENT, MIN_BEFORE = 7, 28, 30, 100
NOTE = ("The verifiers saw the result before they decided, so agreement is probably higher than with an independent check. "
        "Campaigns without a decision are not counted.")


def share(k: int, n: int) -> dict:
    """k of n with the 95% interval of Wilson, which also works for few cases."""
    if not n:
        return {"count": 0, "of": 0, "share": None, "low": None, "high": None}
    z, p = 1.96, k / n
    mid, half, base = p + z * z / (2 * n), z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)), 1 + z * z / n
    return {"count": k, "of": n, "share": round(p, 4), "low": round(max(0.0, (mid - half) / base), 4), "high": round(min(1.0, (mid + half) / base), 4)}


def _measures(rows: list[dict]) -> dict:
    faulty, genuine = ([r["risk_level"] for r in rows if r["outcome"] == o] for o in ("faulty", "genuine"))
    return {"faulty_not_low": share(sum(x != "low_concern" for x in faulty), len(faulty)),
            "faulty_missed_as_low": share(faulty.count("low_concern"), len(faulty)),
            "genuine_flagged_high": share(genuine.count("high_concern"), len(genuine)),
            "genuine_low": share(genuine.count("low_concern"), len(genuine))}


def report(desk: Desk, days: int) -> dict:
    rows = desk.decisions(now(days=days))
    outcomes = Counter(r["outcome"] for r in rows)
    shown = Counter(c for r in rows for c in r["codes"])
    wrong = Counter(c for r in rows for c in r["wrong_codes"] if c in r["codes"])
    return {"days": days, "decided": len(rows), "outcomes": {o: outcomes[o] for o in ("genuine", "faulty", "unsure")},
            "enough_decisions": min(outcomes["genuine"], outcomes["faulty"]) >= ENOUGH,
            **_measures(rows),
            "by_script": {s: _measures([r for r in rows if r["script"] == s]) for s in ("bangla", "latin")},
            "signals": [{"code": c, "marked_wrong": share(wrong[c], n)} for c, n in shown.most_common()],
            "alarms": alarms(desk), "note": NOTE}


def _changed(name: str, what: str, events: list, hit: Callable[[tuple], bool], only_up: bool) -> list[dict]:
    """The last 7 days against the 28 days before: at least 10 points, and too much for chance (p < 0.001)."""
    edge = now(days=RECENT_DAYS)
    new, old = [hit(e) for e in events if e[0] >= edge], [hit(e) for e in events if e[0] < edge]
    if len(new) < MIN_RECENT or len(old) < MIN_BEFORE:
        return []
    a, b, p = sum(new) / len(new), sum(old) / len(old), (sum(new) + sum(old)) / (len(new) + len(old))
    error = math.sqrt(p * (1 - p) * (1 / len(new) + 1 / len(old)))
    if abs(a - b) < 0.10 or (only_up and a < b) or math.erfc(abs(a - b) / error / math.sqrt(2)) >= 0.001:
        return []
    return [{"code": name, "message": f"{what}: {a:.0%} in the last {RECENT_DAYS} days, {b:.0%} in the {BEFORE_DAYS} days before."}]


def alarms(desk: Desk) -> list[dict]:
    events = desk.events(now(days=RECENT_DAYS + BEFORE_DAYS))
    out = _changed("HIGH_SHARE_CHANGED", "Campaigns with high concern", events, lambda e: e[1] == "high_concern", only_up=False)
    out += _changed("MORE_UNREADABLE", "Campaigns with a document that could not be used", events, lambda e: bool(UNREAD & set(e[2])), only_up=True)
    missed = sum(r["outcome"] == "faulty" and r["risk_level"] == "low_concern" for r in desk.decisions(now(days=30)))
    if missed >= 3:
        out.append({"code": "FAULTS_MISSED", "message": f"{missed} campaigns that verifiers found faulty in the last 30 days had low concern."})
    seconds = desk.waiting()[1]
    if seconds > 900:
        out.append({"code": "JOBS_WAITING", "message": f"A campaign has been waiting for its analysis for {seconds / 60:.0f} minutes."})
    if (failed := desk.failed_since(now(days=1))) >= 3:
        out.append({"code": "JOBS_FAILED", "message": f"{failed} analyses failed in the last 24 hours."})
    return out


ALARM_CODES = ("HIGH_SHARE_CHANGED", "MORE_UNREADABLE", "FAULTS_MISSED", "JOBS_WAITING", "JOBS_FAILED")
