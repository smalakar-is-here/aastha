"""Descriptions of the final test that were not planned beforehand (frozen models and cut-offs; nothing is tuned).

  operating_points  recall at several false-alarm rates: where do links help?
  script            campaigns in Bangla and in Latin script: false alarms and the checks behind them, per block
  twins             share flagged at the fixed cut-off for every fault and its honest twin
Usage: python describe_test.py --dir /work/results2 --out FILE
"""
import argparse
import json
import pickle

import numpy as np
from scipy.stats import ttest_rel

import __main__
import risk_eval2
from risk_eval2 import FEATS, TEST, cat, link_probs, load, ms, recall_at, rule_probs, script, table
from twin_test import TWINS

ap = argparse.ArgumentParser()
ap.add_argument("--dir", required=True)
ap.add_argument("--out", required=True)
a = ap.parse_args()
for n, v in vars(risk_eval2).items():
    if isinstance(v, type):
        setattr(__main__, n, v)  # the models were pickled by risk_eval2.py run as a script
pk, prot = pickle.load(open(f"{a.dir}/risk_models.pkl", "rb")), json.load(open(f"{a.dir}/risk_protocol.json"))
M, cut, pick = pk["models"], prot["matcher"]["min_probability"], prot["chosen"]
blocks = [load(a.dir, s) for s in TEST]
tabs = [table(b, link_probs(pk["matcher"], b), cut) for b in blocks]
rule = [table(b, rule_probs(b), 0.5) for b in blocks]
out = {"operating_points": {}, "script": {}, "twins": {}}
for k in ("noisy_or", "logit_mono", "spline_mono", pick, "checks_only", "links_only", "rules_for_links"):
    s = [(t["y"], M[k].score(t)) for t in (rule if k == "rules_for_links" else tabs)]
    out["operating_points"][k] = {str(f): ms([recall_at(y, v, f) for y, v in s]) for f in (0.01, 0.02, 0.05, 0.1, 0.2, 0.3)}
c = prot["validation"][pick]["cut_5fpr"]
per = {g: {"flagged": [], "name_flag": [], "name_difference": [], "name_not_found": []} for g in ("bangla", "latin")}
for t in tabs:
    fl, y, g = M[pick].score(t) >= c, t["y"], np.array([script(r) for r in t["rows"]])
    none = np.array([r["name_sim"] is None for r in t["rows"]])
    for h in per:
        m = (g == h) & (y == 0)
        per[h]["flagged"].append(fl[m].mean())
        per[h]["name_flag"].append(t["F"][m, FEATS.index("name_flag")].mean())
        per[h]["name_difference"].append(t["F"][m, FEATS.index("name_difference")].mean())
        per[h]["name_not_found"].append(none[m].mean())
out["script"] = {q: {h: float(np.mean(per[h][q])) for h in per} | {"paired_t_p": float(ttest_rel(per["bangla"][q], per["latin"][q]).pvalue) if np.std(np.subtract(per["bangla"][q], per["latin"][q])) > 0 else 1.0}
                 for q in per["bangla"]}
T = cat(tabs)
fl, no = M[pick].score(T) >= c, M["noisy_or"].score(T) >= prot["validation"]["noisy_or"]["cut_5fpr"]
R = T["rows"]
honest = np.array([not r["faulty"] for r in R])
nf = T["F"][:, FEATS.index("name_flag")] > 0
bn = np.array([script(r) == "bangla" for r in R])
out["script"]["honest_flagged_without_name_warning"] = {"bangla": float(fl[honest & bn & ~nf].mean()), "latin": float(fl[honest & ~bn & ~nf].mean())}
for n, (bad, good) in TWINS.items():
    p, q = np.array([bool(r["faults"]) and bad(r) for r in R]), np.array([not r["faults"] and good(r) for r in R])
    out["twins"][n] = {"fault": [int(p.sum()), float(fl[p].mean())], "honest": [int(q.sum()), float(fl[q].mean())]}
s = np.array([r["faulty"] and fl[i] for i, r in enumerate(R)])
out["false_alarm_shares"] = {h: float(np.mean([h in R[i]["honest"] for i in np.nonzero(honest & fl)[0]])) for h in sorted({h for r in R for h in r["honest"]})}
out["false_alarms"] = int((honest & fl).sum())
json.dump(out, open(a.out, "w"), indent=1)
for k, v in out["operating_points"].items():
    print(k, {f: f"{100 * x['mean']:.1f}" for f, x in v.items()})
print(json.dumps({k: out[k] for k in ("script", "twins", "false_alarm_shares", "false_alarms")}, indent=1))
