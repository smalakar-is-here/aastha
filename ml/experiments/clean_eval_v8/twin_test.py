"""Twin test: can a model tell a fault from an honest campaign that shows the same facts?

Some faults have an honest twin: a volunteer collects for two patients, a family moves to another hospital, a family
appeals again with a new number. What the reviewer sees is the same, so no model should do better than guessing
(AUROC 0.5). If one does, the generator has left a trace. Each pair is tested with a small boosted-tree model on the 14
inputs of the risk scorer. The statistic is the mean AUROC of three random five-fold cross-validations; its p-value is
the share of 200 random permutations of the labels that reach it. Only tuning blocks are used.

  python twin_test.py --match 'GLOB[,GLOB]' --blocks 'GLOB[,GLOB]' --out FILE
trains a link classifier on the --match blocks (the last one is used for early stopping) and tests the twins in the
--blocks; 'A;B' in both options joins two halves. risk_eval3.py calls the same functions for the tuning blocks.
"""
import argparse
import glob
import json
import multiprocessing
import pickle
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedKFold, cross_val_predict

HM, DH = "HOSPITAL_MISMATCH", "DOCS_DIFFERENT_HOSPITALS"
TWINS = {  # name -> (is it the fault alone?, is it the honest twin?)
    "number of another campaign / shared collector": (lambda r: r["faults"] == ["payment_shared"], lambda r: "shared_collector" in r["honest"]),
    "re-post, other number / family appeals again with a new number": (
        lambda r: r["faults"] == ["duplicate_appeal"], lambda r: "new_number" in r["honest"] and "updated_papers" not in r["honest"]),
    "all pages from another hospital / moved hospital": (
        lambda r: r["faults"] == ["hospital_mismatch"] and HM in r["signals"], lambda r: "moved_hospital" in r["honest"] and r["link_type"] is None),
    "one page from another hospital / older document": (
        lambda r: r["faults"] == ["hospital_mismatch"] and HM not in r["signals"], lambda r: "older_document" in r["honest"] and r["link_type"] is None),
    "other illness / illness worded differently": (
        lambda r: r["faults"] == ["diagnosis_mismatch"], lambda r: "illness_wording" in r["honest"] and r["link_type"] is None)}


def _auroc(job):
    X, y, perm = job
    y = y if perm < 0 else np.random.default_rng(perm).permutation(y)
    m = HistGradientBoostingClassifier(max_depth=3, max_iter=80, learning_rate=0.06, random_state=0)
    z = [cross_val_predict(m, X, y, cv=StratifiedKFold(5, shuffle=True, random_state=k), method="predict_proba")[:, 1] for k in range(3)]
    return float(np.mean([roc_auc_score(y, v) for v in z]))


def twin_test(F, rows, names, permutations=200, workers=3):
    out = {}
    with ProcessPoolExecutor(workers, mp_context=multiprocessing.get_context("spawn")) as ex:
        for n, (bad, good) in TWINS.items():
            p, q = np.array([bool(r["faults"]) and bad(r) for r in rows]), np.array([not r["faults"] and good(r) for r in rows])
            i = np.nonzero(p | q)[0]
            y, X = p[i].astype(int), F[i]
            out[n] = {"faulty": int(y.sum()), "honest": int(len(y) - y.sum())}
            v = list(ex.map(_auroc, [(X, y, k) for k in range(-1, permutations)], chunksize=5))
            out[n] |= {"auroc": v[0], "p": (1 + sum(x >= v[0] for x in v[1:])) / (1 + permutations), "guessing_95": [float(x) for x in np.percentile(v[1:], [2.5, 97.5])],
                       "single_inputs": {names[c]: float(roc_auc_score(y, X[:, c])) for c in range(X.shape[1])}}
    return out


def pair_traces(blocks):
    """For every relation: how often does a pair feature take one and the same value? (1.0 = always, a trace if the relation does not imply it)"""
    f, X, y = blocks[0]["features"], np.concatenate([b["X"] for b in blocks]), np.concatenate([b["y"] for b in blocks])
    out = {}
    for j, r in enumerate(blocks[0]["relations"]):
        out[r] = {"n": int((y == j).sum())}
        for i, n in enumerate(f if out[r]["n"] else []):  # some relations of the service do not occur in the benchmark
            v, c = np.unique(X[y == j, i], return_counts=True)
            out[r][n] = [round(float(v[c.argmax()]), 3), round(float(c.max() / c.sum()), 3)]
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--blocks", required=True)
    ap.add_argument("--match", required=True)
    ap.add_argument("--cut", type=float, default=0.8)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    from risk_eval3 import FEATS, cat, decide, link_probs, link_scores, rule_probs, table, train_matcher

    rd = lambda g: [pickle.load(open(p, "rb")) for q in g.split(",") for p in sorted(glob.glob(q))]  # noqa: E731
    halves = [(rd(m), rd(b)) for m, b in zip(a.match.split(";"), a.blocks.split(";"), strict=True)]
    te = [b for _, t in halves for b in t]
    Y, j = np.concatenate([b["y"] for b in te]), te[0]["features"].index("amount_ratio")
    drop = {"learned": [], "without_amount": [j], "without_page_hashes": [te[0]["features"].index(x) for x in ("min_doc_hamming", "doc_reused")]}
    cp = lambda b, d: {**b, "X": np.where(np.isin(np.arange(b["X"].shape[1]), d), 0, b["X"]).astype(np.float32)}  # noqa: E731
    out, tabs = {"links": {"rules": link_scores(Y, np.concatenate([decide(rule_probs(b), 0.5) for b in te]))}}, []
    for n, d in drop.items():
        k = []
        for tr, t in halves:
            m = train_matcher([cp(b, d) for b in tr[:-1]], [cp(b, d) for b in tr[-1:]])
            P = [link_probs(m, cp(b, d)) for b in t]
            k += [decide(p, a.cut) for p in P]
            tabs += [table(b, p, a.cut) for b, p in zip(t, P)] if n == "learned" else []
        out["links"][n] = link_scores(Y, np.concatenate(k))
    T = cat(tabs)
    out |= {"twins": twin_test(T["F"], T["rows"], FEATS), "pairs": pair_traces(te)}
    json.dump(out, open(a.out, "w"), indent=1)
    for n, v in out["twins"].items():
        print(f"{n}: faulty {v['faulty']} honest {v['honest']} AUROC {v['auroc']:.2f} p {v['p']:.3f} guessing {v['guessing_95'][0]:.2f} to {v['guessing_95'][1]:.2f}")
    for r, v in out["pairs"].items():
        print(r, v)
    for n, v in out["links"].items():
        print(n, {r: (round(x["precision"], 3), round(x["recall"], 3), round(x["f1"], 3), x["fp"]) if isinstance(x, dict) else round(x, 3) for r, x in v.items()})
