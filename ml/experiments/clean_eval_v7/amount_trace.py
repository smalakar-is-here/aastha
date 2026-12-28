"""How the first run found stolen documents: the link classifier used the amount, a trace of the generator synth_v7.py.

In synth_v7.py a campaign with stolen documents asks for exactly the amount of the campaign it stole from. This script
scores the true pairs of the relation "document reused" in the test blocks of the first run twice with the frozen
classifier of that run: as generated, and with the amount of one side changed by 2 to 26%.
Usage: python amount_trace.py --dir /work/results --out FILE     (first run only)
"""
import argparse
import glob
import json
import pickle

import numpy as np

import __main__
import risk_eval
from risk_eval import REL, TEST, decide, link_probs

ap = argparse.ArgumentParser()
ap.add_argument("--dir", required=True)
ap.add_argument("--out", required=True)
a = ap.parse_args()
for n, v in vars(risk_eval).items():
    if isinstance(v, type):
        setattr(__main__, n, v)  # the models were pickled by risk_eval.py run as a script
pk = pickle.load(open(f"{a.dir}/risk_models.pkl", "rb"))
cut, j = json.load(open(f"{a.dir}/risk_protocol.json"))["matcher"]["min_probability"], REL.index("document_reuse")
c = dict.fromkeys(["pairs", "equal_amount", "found", "found_with_other_amount", "hash_above_24", "found_hash_above_24", "found_hash_above_24_with_other_amount"], 0)
for s in TEST:
    b = pickle.load(open(glob.glob(f"{a.dir}/blocks/block_{s}*.pkl")[0], "rb"))
    f, X, m = b["features"], b["X"], b["y"] == j
    far, found = X[:, f.index("min_doc_hamming")] > 24, decide(link_probs(pk["matcher"], b), cut) == j
    X2 = X.copy()
    X2[m, f.index("amount_ratio")] = np.random.default_rng(s).uniform(0.74, 0.98, m.sum())
    other = decide(link_probs(pk["matcher"], {**b, "X": X2}), cut) == j
    for k, v in (("pairs", m), ("equal_amount", m & (X[:, f.index("amount_ratio")] == 1)), ("found", m & found), ("found_with_other_amount", m & other),
                 ("hash_above_24", m & far), ("found_hash_above_24", m & far & found), ("found_hash_above_24_with_other_amount", m & far & other)):
        c[k] += int(v.sum())
json.dump(c, open(a.out, "w"), indent=1)
print(c)
