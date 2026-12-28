"""Counts behind the blocks with other conditions (frozen models and cut-offs; nothing is tuned).

The generator draws every campaign as faulty with a given probability, so the realized share differs a little
from the nominal one (5% became 5.9%). The article therefore reports counts.
Usage: python shift_counts.py --dir /work/results2 --out FILE
"""
import argparse
import glob
import json
import pickle

import numpy as np

import __main__
import risk_eval2
from risk_eval2 import link_probs, table

ap = argparse.ArgumentParser()
ap.add_argument("--dir", required=True)
ap.add_argument("--out", required=True)
a = ap.parse_args()
for n, v in vars(risk_eval2).items():
    if isinstance(v, type):
        setattr(__main__, n, v)  # the models were pickled by risk_eval2.py run as a script
pk, prot = pickle.load(open(f"{a.dir}/risk_models.pkl", "rb")), json.load(open(f"{a.dir}/risk_protocol.json"))
M, cut, pick = pk["models"], prot["matcher"]["min_probability"], prot["chosen"]
test = json.load(open(f"{a.dir}/risk_test.json"))["shifts"]
out = {}
for tag in ("p05", "p10", "p20", "n00", "n05", "n20", "r00"):
    bs = [pickle.load(open(p, "rb")) for p in sorted(glob.glob(f"{a.dir}/blocks/block_8*_{tag}.pkl"))]
    assert len(bs) == 3
    ts = [table(b, link_probs(pk["matcher"], b), cut) for b in bs]
    out[tag] = {"campaigns": int(sum(len(t["y"]) for t in ts)), "faulty": int(sum(t["y"].sum() for t in ts))}
    for k in (pick, "noisy_or"):
        c = prot["validation"][k]["cut_5fpr"]
        fl = [M[k].score(t) >= c for t in ts]
        tp, fp = [int((f & (t["y"] == 1)).sum()) for f, t in zip(fl, ts)], [int((f & (t["y"] == 0)).sum()) for f, t in zip(fl, ts)]
        want = test[tag]["scorers"][k]  # the same campaigns must be flagged as in the final test
        assert abs(np.mean([1000 * f.mean() for f in fl]) - want["flagged_per_1000@cut_5fpr"]["mean"]) < 1e-6
        assert abs(np.mean([x / t["y"].sum() for x, t in zip(tp, ts)]) - want["recall@cut_5fpr"]["mean"]) < 1e-9
        out[tag][k] = {"faulty_flagged": sum(tp), "honest_flagged": sum(fp), "by_block": [tp, fp, [int(t["y"].sum()) for t in ts]]}
json.dump(out, open(a.out, "w"), indent=1)
print(json.dumps(out))
