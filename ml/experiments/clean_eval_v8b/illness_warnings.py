"""How often is an illness warning raised, by script and by version of the service? No model is involved.

  python illness_warnings.py --blocks 'GLOB'
"""
import argparse
import glob
import pickle
from collections import Counter, defaultdict

ap = argparse.ArgumentParser()
ap.add_argument("--blocks", required=True)
a = ap.parse_args()
n, w, ok = defaultdict(Counter), defaultdict(Counter), defaultdict(Counter)
for p in sorted(glob.glob(a.blocks)):
    b = pickle.load(open(p, "rb"))
    for r in b["campaigns"]:
        s = "Bangla" if r["lang"] == "bn" else "Latin"
        flag = "DIAGNOSIS_MISMATCH" in r["signals"]
        g = "another illness" if "diagnosis_mismatch" in r["faults"] else None if r["faulty"] else "honest, other wording" if "illness_wording" in r["honest"] else "honest, same wording"
        for x in ([f"{g}, {s}"] if g else []) + [f"all, {s}"]:
            n[b["service"]][x] += 1
            w[b["service"]][x] += flag
            ok[b["service"]][x] += r["ok"]["illness"]
for x in sorted(n["current"]):
    print(f"{x:32s}", " | ".join(f"{k}: warning {w[k][x]:4d} of {n[k][x]:4d} = {100 * w[k][x] / n[k][x]:5.2f}%, illness read {100 * ok[k][x] / n[k][x]:5.1f}%" for k in ("before", "round1", "current") if n[k][x]))
