"""Scores on the selection data for the tables of the paper (training and validation images only, no test image is opened).

  python selection.py <selection folder> --rx trocrL,trocrB,q3vl4b --dhp trocrL,trocrB,cnxv2B-syn,cnxS-syn --out selection.json
"""
import argparse
import json
import math

import numpy as np
from collections import Counter

import fuse


def share(ok):
    ok = np.asarray(ok, bool)
    return {"n": len(ok), "right": int(ok.sum()), "share": float(ok.mean()), "se": math.sqrt(ok.mean() * (1 - ok.mean()) / len(ok))}


ap = argparse.ArgumentParser()
ap.add_argument("folder")
for o in ("--rx", "--dhp", "--out"):
    ap.add_argument(o, required=True)
a = ap.parse_args()
rx, dhp = a.rx.split(","), a.dhp.split(",")
df, brand, names = fuse.labels()
F, n = fuse.folds_of(a.folder, rx, df, brand), len(rx)
allc = sum(F, [])
known = [set(df[(df.set == "rx") & (df.split == "train") & (df.fold != k)].text) for k in range(fuse.C.FOLDS)]
seen = np.array([g in known[k] for k, T in enumerate(F) for _, g, _, _ in T])
block = np.array([k for k, T in enumerate(F) for _ in T])
best = lambda cols: np.array([c[int(X[:, cols].sum(1).argmax())] == g for _, g, c, X in allc])  # noqa: E731
eq = best(list(range(n)))
out = {"rx": {"single": {t: share(best([j])) for j, t in enumerate(rx)}, "equal": share(eq), "equal_known": share(eq[seen]), "equal_new": share(eq[~seen]),
              "equal_by_block": [share(eq[block == k]) for k in range(fuse.C.FOLDS)],
              "without": {t: share(best([q for q in range(n) if q != j])) for j, t in enumerate(rx)} if n > 1 else {},
              "fitted": share(fuse.cross(F, n, list(range(n + 1)))), "fitted_with_word_lists": share(fuse.cross(F, n)),
              "truth_among_candidates": share([g in c for _, g, c, _ in allc])}}
T = fuse.dhp_table(a.folder, dhp, "fold0", names)
out["dhp"] = {"single": {t: share([names[int(X[:, j].argmax())] == g for _, g, _, X in T]) for j, t in enumerate(dhp)},
              "equal": share([names[int(X.sum(1).argmax())] == g for _, g, _, X in T]), "fitted": share(fuse.cross_dhp(T)), "weights": dict(zip(dhp, fuse.fit_dhp(T).tolist()))}
json.dump(out, open(a.out, "w", encoding="utf-8"), indent=1)
for s in ("rx", "dhp"):
    for k, v in out[s].items():
        print(s, k, {t: f"{100 * x['share']:.2f}" for t, x in v.items()} if k in ("single", "without") else v if isinstance(v, list) or k == "weights" else f"{100 * v['share']:.2f} +-{100 * v['se']:.2f}")
