"""Scores the adapted final reader on the 1,115 test images, once, against the same reader before the adaptation (trocrB_full, seed 0, version 8).
python final_score.py <vsc_full_s5.jsonl> <trocrB_full.jsonl> <accepted words.json> <Test_Labels.csv> <out.json>"""
import json, os, shutil, sys, tempfile
import numpy as np, pandas as pd
from scipy.stats import binomtest
import vsca as V
if __name__ == "__main__":
    assert not os.path.exists(sys.argv[5]), "already scored"
    t = pd.read_csv(sys.argv[4]).dropna(); gold = {"test/" + a: V.C.norm(b) for a, b in t.itertuples(index=False)}
    train = {V.C.norm(b) for b in pd.read_csv(sys.argv[4].replace("Test_Labels", "Train_Label")).dropna().iloc[:, 1]}
    used = {"test/" + a for a, _ in json.load(open(sys.argv[3]))}
    with tempfile.TemporaryDirectory() as d:  # one file per reader: the folder of version 8 also has a second seed
        shutil.copy(sys.argv[1], f"{d}/vsc_full.jsonl"), shutil.copy(sys.argv[2], f"{d}/before_full.jsonl")
        T = {a: {k: c[int(X[:, 0].argmax())] for k, _, c, X in V.F.rx_table(d, [a], "full", {}, set())} for a in ("before", "vsc")}
    keys = sorted(gold); assert all(sorted(v) == keys for v in T.values()) and len(keys) == 1115
    O = {a: np.array([v[k] == gold[k] for k in keys]) for a, v in T.items()}
    F = {a: np.array([V.canon(v[k]) == V.canon(gold[k]) for k in keys]) for a, v in T.items()}
    new, acc = np.array([gold[k] not in train for k in keys]), np.array([k in used for k in keys])
    def pair(Q, m):
        b, v = Q["before"][m], Q["vsc"][m]; up, down = int((v & ~b).sum()), int((b & ~v).sum())
        return dict(n=int(m.sum()), before=int(b.sum()), after=int(v.sum()), gain=float(v.mean() - b.mean()), repaired=up, damaged=down, p=float(binomtest(up, up + down).pvalue) if up + down else 1.0)
    every = np.ones(len(keys), bool)
    R = {"exact": pair(O, every), "equal dosage forms": pair(F, every), "known words": pair(O, ~new), "new words": pair(O, new), "accepted by VSCA": pair(O, acc), "not accepted": pair(O, ~acc)}
    R["helps"] = bool(R["exact"]["gain"] >= 0.0065 and R["exact"]["p"] < 0.05)
    json.dump(R, open(sys.argv[5], "w"), indent=1); print(json.dumps(R, indent=1))
