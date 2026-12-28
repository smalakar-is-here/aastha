"""Clean rerun, step 5b: the frozen models on the same campaigns with perfect text and with OCR text.

Nothing is fitted or tuned here. Both blocks hold the first 500 campaigns of the first test block; the second one
was built with build_block.py --ocr. Differences are bootstrapped over campaigns (paired).
Usage: python risk_ocr.py --dir RESULTS --clean block.pkl --ocr block_ocr.pkl   (first run: --protocol risk_eval)
"""
import argparse
import importlib
import json
import os
import pickle

import numpy as np
from sklearn.metrics import roc_auc_score

import __main__

ap = argparse.ArgumentParser()
ap.add_argument("--dir", required=True)
ap.add_argument("--clean", required=True)
ap.add_argument("--ocr", required=True)
ap.add_argument("--protocol", default="risk_eval2", help="risk_eval (first run) or risk_eval2")
a = ap.parse_args()
risk_eval = importlib.import_module(a.protocol)
at, link_probs, link_scores, decide, recall_at, rule_probs, table = (
    getattr(risk_eval, n) for n in ("at", "link_probs", "link_scores", "decide", "recall_at", "rule_probs", "table"))
dst = f"{a.dir}/risk_ocr.json"
if os.path.exists(dst):
    raise SystemExit("risk_ocr.json exists: this comparison was already scored once")
for name, v in vars(risk_eval).items():
    if isinstance(v, type):
        setattr(__main__, name, v)  # the models were pickled by the protocol script
prot, pk = json.load(open(f"{a.dir}/risk_protocol.json")), pickle.load(open(f"{a.dir}/risk_models.pkl", "rb"))
m, models, cut = pk["matcher"], pk["models"], prot["matcher"]["min_probability"]
out, T, L = {"chosen": prot["chosen"]}, {}, {}
for name, path in (("perfect_text", a.clean), ("ocr_text", a.ocr)):
    b = pickle.load(open(path, "rb"))
    P = link_probs(m, b)
    T[name], L[name] = table(b, P, cut), b
    rows = b["campaigns"]
    ok = {l: {k: float(np.mean([r["ok"][k] for r in rows if r["lang"] == l])) for k in rows[0]["ok"]} for l in sorted({r["lang"] for r in rows})}
    codes = sorted({c for r in rows for c in r["signals"]})
    out[name] = {"campaigns": len(rows), "faulty": int(sum(r["faulty"] for r in rows)), "pairs": len(b["y"]),
                 "matcher": link_scores(b["y"], decide(P, cut)), "rules": link_scores(b["y"], decide(rule_probs(b), 0.5)),
                 "document_name_found": float(np.mean([r["name_sim"] is not None for r in rows])),
                 "document_amount_found": float(np.mean([r["amount_ratio"] is not None for r in rows])),
                 "claim_extraction_ok": ok,
                 "signal_rate": {g: {c: float(np.mean([c in r["signals"] for r in rows if r["faulty"] == f])) for c in codes} for g, f in (("honest", False), ("faulty", True))}}
y = T["perfect_text"]["y"]
assert (y == T["ocr_text"]["y"]).all()
rng = np.random.default_rng(0)
out["scorers"] = {}
for k in dict.fromkeys([prot["chosen"], "noisy_or", "logit_mono", "stack_mono", "shipped_formula"]):
    s, c = {n: models[k].score(t) for n, t in T.items()}, prot["validation"][k]["cut_5fpr"]
    r = {n: {"recall_at_5fpr": recall_at(y, v), "auroc": float(roc_auc_score(y, v)), **{f"{q}@cut_5fpr": x for q, x in at(y, v, c).items()}} for n, v in s.items()}
    d = []
    for _ in range(2000):
        i = rng.integers(0, len(y), len(y))
        d.append([recall_at(y[i], s["ocr_text"][i]) - recall_at(y[i], s["perfect_text"][i]), roc_auc_score(y[i], s["ocr_text"][i]) - roc_auc_score(y[i], s["perfect_text"][i])])
    lo, hi = np.percentile(np.array(d), [2.5, 97.5], axis=0)
    r["difference_ci95"] = {"recall_at_5fpr": [float(lo[0]), float(hi[0])], "auroc": [float(lo[1]), float(hi[1])]}
    out["scorers"][k] = r
json.dump(out, open(dst, "w"), indent=2)
print(json.dumps(out, indent=1))
