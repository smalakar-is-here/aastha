"""Descriptions written AFTER the test was scored (30 December 2026). They choose nothing.
python describe.py <readings> <medicine.csv> <read.json> <Test_Labels.csv> <out.json> <label_check.csv>"""
import csv, json, sys
from collections import Counter
import numpy as np, pandas as pd
from rapidfuzz.distance import Levenshtein
import vsca as V
if __name__ == "__main__":
    brand, gen = V.C.medicines(sys.argv[2]); lists = set(brand) | set(gen); out = {}
    _, A, G = V._load((sys.argv[1], "three", lists))
    R = json.load(open(sys.argv[3]))["sets"]; t = pd.read_csv(sys.argv[4]).dropna()
    gold = {"test/" + a: V.C.norm(b) for a, b in t.itertuples(index=False)}; q = R["three/readings"]; keys = list(q); train = {g for x in G for g in x}
    ok = np.array([V.canon(q[k]) == V.canon(gold[k]) for k in keys]); new = np.array([gold[k] not in train for k in keys])
    s, c = np.array(R["three/forms"]["score"]), np.array(R["three/forms"]["confidence"]); r = {t: np.array(v["VSCA, safe"], bool) for t, v in R["three/forms"]["rules"].items()}
    # the same number of accepted words, chosen by the confidence of the readers
    rng = np.random.default_rng(3); B = rng.integers(0, len(ok), (5000, len(ok)))
    for tg, a in r.items():
        b = np.zeros(len(ok), bool); b[np.argsort(-c, kind="stable")[:a.sum()]] = True
        d = [ok[i][a[i]].mean() - ok[i][b[i]].mean() for i in B]
        out[f"same_number_{tg}"] = dict(n=int(a.sum()), vsca=ok[a].mean(), confidence=ok[b].mean(), lo=np.percentile(d, 2.5), hi=np.percentile(d, 97.5))
    d = [V.aurc(ok[i], c[i]) - V.aurc(ok[i], s[i]) for i in B[:2000]]; out["aurc_gain"] = dict(gain=V.aurc(ok, c) - V.aurc(ok, s), lo=np.percentile(d, 2.5), hi=np.percentile(d, 97.5))
    # does the assumption hold? right readings by class, blocks and test
    out["by_class"] = {"blocks": [dict(known=float(a[2][~a[3]].mean()), new=float(a[2][a[3]].mean()), share=float(a[3].mean())) for a in A], "test": dict(known=float(ok[~new].mean()), new=float(ok[new].mean()), share=float(new.mean()))}
    pool = lambda z: np.concatenate([a[2][a[3] == z] for a in A]).mean()
    out["by_class"]["pooled"] = dict(known=float(pool(False)), new=float(pool(True)))
    # labels that are probably wrong: all three readers agree, their reading is a listed medicine, the label is not, and one or two letters differ
    rows, n = [], Counter(); T = V.tables(sys.argv[1], V.SETS["three"], lists); full = [("train", x) for t_ in T for x in t_]
    for part, (k, g, cand, X) in full:
        own = {cand[int(X[:, j].argmax())] for j in range(3)}
        if len(own) == 1:
            w = own.pop(); n["agree"] += 1
            if V.canon(w) != V.canon(g):
                n["agree, not the label"] += 1
                if w in lists and g not in lists and Levenshtein.distance(w, g) <= 2:
                    n["probably a wrong label"] += 1; rows.append([k, g, w])
    out["labels_training_blocks"] = {**n, "images": len(full)}
    csv.writer(open(sys.argv[6], "w", newline="", encoding="utf-8")).writerows([["image", "published_label", "reading_of_all_three", "your_decision(label/reading/other)", "right_text"]] + [x + ["", ""] for x in rows])
    json.dump(out, open(sys.argv[5], "w"), indent=1, default=float); print(json.dumps(out, indent=1, default=float))
