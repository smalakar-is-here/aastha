"""All numbers of the final test for the paper (version 8). Written on 27 December 2026, before the test images were read.

  python final_stats.py --readings readings.json --frozen frozen.json --sel <selection folder> --v7 gate_test_predictions.csv --out final_test.json

Fixed beforehand:
  rx   main result: exact matches of the combination on all 1,115 test words, 95% bootstrap interval over the images.
       Two planned comparisons with the exact McNemar test, corrected with Holm: against the best single reader of the selection
       data (trocrL) and against the final result of paper version 7 (column "likelihood").
       Also reported: each single model, words that occur in the training labels and new words, character error rate.
  dhp  main result: accuracy of the combination on all 780 official test images, 95% interval.
       One planned comparison: against the best single model of the selection data (trocrL).
  Confidence: cut-offs at which 90% and 95% of the accepted words are right are set on the selection data and applied to the test.
The labels of the test images are used as published. Published results of others are not tested against, because only their
percentages are known; the paper gives our interval next to them.
"""
import argparse
import csv
import hashlib
import json
from collections import Counter

import numpy as np
from rapidfuzz.distance import Levenshtein
from scipy.stats import binomtest

import fuse

BEST = "trocrL"


def boot(x, n=10000):
    x = np.asarray(x, float)
    r = np.random.default_rng(0)
    m = np.array([x[r.integers(0, len(x), len(x))].mean() for _ in range(n)])
    return [float(v) for v in np.quantile(m, [0.025, 0.975])]


def share(ok):
    ok = np.asarray(ok, bool)
    return {"n": len(ok), "right": int(ok.sum()), "share": float(ok.mean()), "ci": boot(ok)} if len(ok) else {"n": 0}


def compare(a, b):
    a, b = np.asarray(a, bool), np.asarray(b, bool)
    up, down = int((a & ~b).sum()), int((~a & b).sum())
    p = binomtest(up, up + down).pvalue if up + down else 1.0
    return {"gain": float(a.mean() - b.mean()), "ci": boot(a.astype(float) - b), "repaired": up, "damaged": down, "p": float(p)}


def holm(ps):
    out, top = [0.0] * len(ps), 0.0
    for r, i in enumerate(np.argsort(ps)):
        top = max(top, min(1.0, ps[i] * (len(ps) - r)))
        out[i] = top
    return out


def cer(pred, gold):
    return sum(Levenshtein.distance(p, g) for p, g in zip(pred, gold)) / sum(map(len, gold))


def cutoff(conf, ok, target):
    """Lowest confidence at which the accepted words reach the target; None if it is never reached with 50 words or more."""
    o = np.argsort(-conf)
    prec = np.cumsum(ok[o]) / np.arange(1, len(o) + 1)
    q = [i for i in range(49, len(o)) if prec[i] >= target]
    return float(conf[o][q[-1]]) if q else None


def accepted(conf, ok, c):
    m = conf >= c
    return {"cutoff": c, "accepted": float(m.mean()), "n": int(m.sum()), "right": float(ok[m].mean()) if m.any() else None}


def main():
    ap = argparse.ArgumentParser()
    for o in ("--readings", "--frozen", "--sel", "--v7", "--out"):
        ap.add_argument(o, required=True)
    a = ap.parse_args()
    R, Z = (json.load(open(p, encoding="utf-8")) for p in (a.readings, a.frozen))
    assert R["frozen_sha256"] == hashlib.sha256(open(a.frozen, "rb").read()).hexdigest()
    df, brand, names = fuse.labels()
    gold = {(r.set, "test/" + r.image): r.text for r in df[df.split == "test"].itertuples()}
    out = {"frozen_sha256": R["frozen_sha256"], "rx_models": Z["rx"], "dhp_models": Z["dhp"], "rx_weights": Z.get("rx_weights"), "dhp_weights": Z.get("dhp_weights")}
    for s, total in (("rx", 1115), ("dhp", 780)):
        if s not in R:
            continue
        K = sorted(R[s])
        assert len(K) == total
        g = [gold[s, k] for k in K]
        conf, pred = np.array([R[s][k][1] for k in K]), [R[s][k][0] for k in K]
        ok = np.array([p == t for p, t in zip(pred, g)])
        one = {t: np.array([q[k] == x for k, x in zip(K, g)]) for t, q in R[s + "_single"].items()}
        z = {"combined": share(ok), "single": {t: share(v) for t, v in one.items()}}
        plan = {f"against_{BEST}": compare(ok, one[BEST])} if BEST in one else {}
        if s == "rx":
            known = set(df[(df.set == "rx") & (df.split == "train")].text)
            seen = np.array([t in known for t in g])
            listed = np.array([t in brand for t in g])
            z |= {"seen": share(ok[seen]), "new": share(ok[~seen]), "new_listed": share(ok[~seen & listed]), "new_unlisted": share(ok[~seen & ~listed]),
                  "cer": cer(pred, g), "cer_single": {t: cer([q[k] for k in K], g) for t, q in R["rx_single"].items()}}
            old = {r["image"]: r for r in csv.DictReader(open(a.v7, encoding="utf-8"))}
            assert set(old) == {k.split("/", 1)[1] for k in K}
            v7 = np.array([old[k.split("/", 1)[1]]["likelihood"] == old[k.split("/", 1)[1]]["gold"] for k in K])
            z["v7"] = share(v7)
            plan["against_v7"] = compare(ok, v7)
            z["label_difference_v7"] = sum(old[k.split("/", 1)[1]]["gold"] != t for k, t in zip(K, g))  # both use the same published labels
            T = sum(fuse.folds_of(a.sel, Z["rx"], df, brand), [])
        else:
            z["by_name_lowest"] = Counter({n: int(ok[[t == n for t in g]].sum()) for n in names}).most_common()[:-11:-1]
            z["errors"] = [[k, t, p] for k, t, p, o in zip(K, g, pred, ok) if not o]
            T = fuse.dhp_table(a.sel, Z["dhp"], "fold0", names)
        for (k, v), p in zip(plan.items(), holm([v["p"] for v in plan.values()])):
            v["p_holm"] = p
        z["planned"] = plan
        P = fuse.pick(T, np.array(Z[s + "_weights"]))
        sc, so = np.array([c for _, _, c in P]), np.array([p == t[1] for (_, p, _), t in zip(P, T)])
        z["selection"] = share(so)
        z["confidence"] = {}
        for t in (0.90, 0.95):
            c = cutoff(sc, so, t)
            z["confidence"][str(t)] = None if c is None else {"selection": accepted(sc, so, c), "test": accepted(conf, ok, c)}
        out[s] = z
        print(s, json.dumps({k: v for k, v in z.items() if k not in ("errors", "by_name_lowest")}, indent=1))
    json.dump(out, open(a.out, "w", encoding="utf-8"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
