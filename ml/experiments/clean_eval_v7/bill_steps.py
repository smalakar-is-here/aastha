"""Clean rerun, step 7b: which part of the amount repair does the work?

A breakdown made after bill_eval.py was scored; nothing is tuned. Four readings of the total line of each bill:
  as_read  digits and commas as OCR wrote them (the baseline of bill_eval.py)
  joined   digit groups separated by a space are joined if they fit the grouping 2,50,000 or 250,000
  regroup  joined, and Bangla digits without commas lose a 0 or 7 that stands where a comma belongs
  full     the production function: as regroup, but a reading for which the items add up to the total wins
Usage: python bill_steps.py --bills DIR/bills_0.json --out FILE
"""
import argparse
import json
import re

from scipy.stats import binomtest

from aastha_ml.common.text import _TOK, _TOTAL_LINE, amount_variants, main_amount, reconcile_bill
from bill_eval import plain_amount

ap = argparse.ArgumentParser()
ap.add_argument("--bills", required=True)
ap.add_argument("--out", required=True)
a = ap.parse_args()


def total(text, regroup):
    for ln in reversed(text.splitlines()):
        toks = _TOK.findall(ln) if _TOTAL_LINE.search(ln) else []
        if toks:
            t = max(toks, key=len)
            v = amount_variants(t)
            return (v[-1] if regroup and re.search(r"[০-৯]", t) and "," not in t else v[0]) if v else None
    return None


rows = json.load(open(a.bills, encoding="utf-8"))
how = {"as_read": plain_amount, "joined": lambda t: total(t, False), "regroup": lambda t: total(t, True), "full": main_amount}
out = {}
for la in ("en", "bn"):
    for q in ("clean", "scan", "photo", "all"):
        g = [r for r in rows if r["lang"] == la and q in (r["quality"], "all")]
        ok = {k: [f(r["text"]) is not None and abs(f(r["text"]) - r["truth"]["amount"]) < 1 for r in g] for k, f in how.items()}
        assert [bool(x) for x in ok["full"]] == [bool(r["ocr"]["amount"]) for r in g] and ok["as_read"] == [r["plain_amount"] for r in g]
        c = {"n": len(g), **{k: sum(v) / len(v) for k, v in ok.items()}, "sum_found": sum(reconcile_bill(r["text"])[1] is True for r in g) / len(g),
             "exact_when_sum_found": None}
        s = [x for x, r in zip(ok["full"], g) if reconcile_bill(r["text"])[1] is True]
        n = [x for x, r in zip(ok["full"], g) if reconcile_bill(r["text"])[1] is not True]
        c["exact_when_sum_found"], c["exact_when_not"] = (sum(s) / len(s) if s else None), (sum(n) / len(n) if n else None)
        for x, y in (("as_read", "joined"), ("joined", "regroup"), ("regroup", "full"), ("joined", "full")):
            up, down = sum(v and not u for u, v in zip(ok[x], ok[y])), sum(u and not v for u, v in zip(ok[x], ok[y]))
            c[f"{x}->{y}"] = {"fixed": up, "broken": down, "p": float(binomtest(up, up + down).pvalue) if up + down else 1.0}
        out[f"{la}/{q}"] = c
json.dump(out, open(a.out, "w"), indent=2)
for k, c in out.items():
    print(k, {x: (round(v, 3) if isinstance(v, float) else v) for x, v in c.items()})
