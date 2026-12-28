"""Write the frozen link classifier and risk scorer of paper version 8 as files of the service (risk/models/evaluated*.json).

Run on a VM, in the folder with risk_eval4.py and its helpers on PYTHONPATH:
  python export_evaluated_models.py --pkl risk_models.pkl --protocol risk_protocol.json --blocks DIR --out OUT
With --blocks it also writes evaluated_engine.json: campaigns of a validation block with the answers of the evaluation, for the tests.
"""
import argparse
import hashlib
import json
import pickle
import sys

import numpy as np
import risk_eval4 as E

for k in ("Trees", "SignedLogit", "Fixed", "Stack"):  # the evaluation was run as a script, so its classes were stored under __main__
    setattr(sys.modules["__main__"], k, getattr(E, k))
ap = argparse.ArgumentParser()
for o in ("--pkl", "--protocol", "--blocks", "--out"):
    ap.add_argument(o, required=True)
a = ap.parse_args()
raw = open(a.pkl, "rb").read()
pk, prot = pickle.loads(raw), json.load(open(a.protocol))
assert prot["chosen"] == "xgb_mono" and prot["round"] == 2
links, risk, cut = pk["matcher"], pk["models"]["xgb_mono"], prot["matcher"]["min_probability"]
assert risk.ix == list(range(len(E.FEATS)))
links.save_model(f"{a.out}/evaluated_links.json")
risk.m.get_booster().save_model(f"{a.out}/evaluated_risk.json")
b = E.load(a.blocks, E.RISK_VA[0])
meta = {"source": "ml/checkpoints/clean_eval_v8b/risk_models.pkl", "source_sha256": hashlib.sha256(raw).hexdigest(), "trained_on": "synthetic campaigns (synth_v8), blocks 15001-15003 and 15201-15204",
        "pair_features": b["features"], "classes": E.REL, "min_probability": cut, "inputs": E.FEATS,
        "route": prot["three_way_cutoffs"]["0.05"], "cutoff_5_percent_false_alarms": prot["validation"]["xgb_mono"]["cut_5fpr"]}
json.dump(meta, open(f"{a.out}/evaluated.meta.json", "w"), indent=1)

P = E.link_probs(links, b)
t = E.table(b, P, cut)
s = risk.score(t)
show = sorted({int(i) for q in (0.02, 0.2, 0.4, 0.6, 0.75, 0.85, 0.95, 0.995) for i in np.argsort(s)[int(q * len(s)):][:5]} | set(np.random.default_rng(0).choice(len(s), 20, False).tolist()))
cases = []
for i in show:
    j, r = np.nonzero(b["ci"] == i)[0], b["campaigns"][i]
    keep = j[np.argsort(-P[j, 2:].max(1))[:12]] if len(j) > 12 else j  # the strongest pairs decide the largest probabilities
    q = {**b, "X": b["X"][keep], "y": b["y"][keep], "ci": np.zeros(len(keep), np.int32), "campaigns": [r], "n": 1}
    f = E.table(q, P[keep], cut)
    if not np.allclose(f["F"][0], t["F"][i]):
        continue
    cases.append({"signals": r["signals"], "amount_ratio": r["amount_ratio"], "name_sim": r["name_sim"], "script": E.script(r), "pairs": [[float(v) for v in x] for x in b["X"][keep]],
                  "links": sorted(E.REL[k] for k in E.decide(P[keep], cut) if k), "inputs": [float(v) for v in t["F"][i]], "score": float(s[i])})
json.dump({"what": "campaigns of validation block 16001 (synthetic) and the answers of the evaluation", "cases": cases}, open(f"{a.out}/evaluated_engine.json", "w"))
print(len(cases), "cases, scores", round(min(c["score"] for c in cases), 3), "to", round(max(c["score"] for c in cases), 3), "with links", sum(bool(c["links"]) for c in cases))
