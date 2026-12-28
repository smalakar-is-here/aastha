"""How often is a name warning raised for honest campaigns and for documents of another person, by script and by form of the name?

  python name_warnings.py --blocks 'GLOB' [--examples 12]
Blocks built with --before (earlier comparison of names) are counted separately. No model is involved.
"""
import argparse
import glob
import pickle
import random
import sys
from collections import Counter, defaultdict

sys.stdout.reconfigure(encoding="utf-8")
ap = argparse.ArgumentParser()
ap.add_argument("--blocks", required=True)
ap.add_argument("--examples", type=int, default=12)
a = ap.parse_args()
n, w, unread, ex = defaultdict(Counter), defaultdict(Counter), defaultdict(Counter), defaultdict(list)
for p in sorted(glob.glob(a.blocks)):
    b = pickle.load(open(p, "rb"))
    k = "before" if b["before"] else "after"
    for r in b["campaigns"]:
        s = "Bangla" if r["lang"] == "bn" else "Latin"
        flag = "PATIENT_NAME_MISMATCH" in r["signals"]
        other = "name_mismatch" in r["faults"]
        if other or not r["faulty"]:
            g = [f"other person, {s}"] if other else [f"honest, {s}", f"honest, {s}, " + ("changed form" if "name_variant" in r["honest"] else "other spelling" if "other_spelling" in r["honest"] else "plain")]
            for x in g:
                n[k][x] += 1
                w[k][x] += flag
                unread[k][x] += r["names"]["read_appeal"] is None
            if flag != other:
                ex[k, g[-1]].append((r["names"]["papers"], r["names"]["appeal"], r["names"]["read_appeal"], r["names"]["read_papers"], round(r["name_sim"] or 0, 2)))
for x in sorted(n["after"]):
    print(f"{x:32s}", " | ".join(f"{k} {w[k][x]:4d} of {n[k][x]:4d} = {100 * w[k][x] / n[k][x]:5.1f}%, no name read {unread[k][x]}" for k in ("before", "after") if n[k][x]))
random.seed(0)
for (k, g), v in sorted(ex.items()):
    if k == "after":
        print("\nwrong,", g, len(v))
        for e in random.sample(v, min(a.examples, len(v))):
            print("  ", e)
