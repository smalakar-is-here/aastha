"""Why are honest Bangla appeals flagged more often than honest Latin ones? Development blocks only (seeds 193xx), never the test blocks.

  python script_gap.py --dir RESULTS     needs risk_protocol.json, risk_models.pkl and blocks/block_193??.pkl in that folder
For the chosen scorer at its cut-off: the share of honest appeals flagged in each script, then the same with one input switched off (set to 0).
"""
import argparse
import glob
import json
import pickle

import numpy as np

import risk_eval3 as R

for k in ("Fixed", "SignedLogit", "Trees", "Stack"):  # the models were saved by the evaluation script itself
    globals()[k] = getattr(R, k)

ap = argparse.ArgumentParser()
ap.add_argument("--dir", required=True)
a = ap.parse_args()
prot, pk = json.load(open(f"{a.dir}/risk_protocol.json")), pickle.load(open(f"{a.dir}/risk_models.pkl", "rb"))
seeds = sorted(int(p[-9:-4]) for p in glob.glob(f"{a.dir}/blocks/block_193??.pkl"))
cut = prot["matcher"]["min_probability"]
tabs = []
for s in seeds:
    b = R.load(a.dir, s)
    P = R.link_probs(pk["matcher"], b)
    t = R.table(b, P, cut)
    t["block"] = np.full(len(t["y"]), s)
    tabs.append(t)
t = R.cat(tabs)
honest = t["y"] == 0
bn = np.array([r["lang"] == "bn" for r in t["rows"]])
out = {"blocks": seeds, "honest": {"bangla": int((honest & bn).sum()), "latin": int((honest & ~bn).sum())}}
print(out)
name = prot["chosen"]
for name in (prot["chosen"], "logit_mono", "xgb_mono"):
    m, c = pk["models"][name], prot["validation"][name]["cut_5fpr"]
    s = m.score(t)
    share = lambda f: (float(f[honest & bn].mean()), float(f[honest & ~bn].mean()))  # noqa: E731
    base = share(s >= c)
    print(f"\n{name}: flagged honest appeals, Bangla {base[0]:.4f} Latin {base[1]:.4f} gap {base[0] - base[1]:+.4f}; recall {float((s >= c)[~honest].mean()):.3f}")
    r = {"flagged": base, "without": {}}
    for i, f in enumerate(R.FEATS):
        q = {**t, "F": t["F"].copy()}
        q["F"][:, i] = 0
        z = share(m.score(q) >= c)
        r["without"][f] = z
        print(f"   without {f:30s} Bangla {z[0]:.4f} Latin {z[1]:.4f} gap {z[0] - z[1]:+.4f}")
    out[name] = r
print("\nmean of each input for honest appeals, and share above zero")
out["inputs"] = {}
for i, f in enumerate(R.FEATS):
    x = t["F"][:, i]
    v = [float(x[honest & bn].mean()), float(x[honest & ~bn].mean()), float((x[honest & bn] > 0.02).mean()), float((x[honest & ~bn] > 0.02).mean())]
    out["inputs"][f] = v
    print(f"   {f:30s} mean Bangla {v[0]:.4f} Latin {v[1]:.4f} | above 0.02: {v[2]:.4f} {v[3]:.4f}")
# flagged honest appeals by the pattern they contain
s = pk["models"][prot["chosen"]].score(t) >= prot["validation"][prot["chosen"]]["cut_5fpr"]
pat = sorted({x for r in t["rows"] for x in r["honest"]})
out["patterns"] = {}
print("\nchosen scorer: honest appeals by pattern (share of appeals with it, share flagged)")
rep = np.array([r["link_type"] == "repeat_campaign" for r in t["rows"]])
for p in pat + ["repeat_campaign", "none"]:
    g = rep if p == "repeat_campaign" else np.array([(not r["honest"] and not r["link_type"]) if p == "none" else p in r["honest"] for r in t["rows"]])
    v = [float(g[honest & bn].mean()), float(s[honest & bn & g].mean()) if (honest & bn & g).any() else None, float(g[honest & ~bn].mean()), float(s[honest & ~bn & g].mean()) if (honest & ~bn & g).any() else None]
    out["patterns"][p] = v
    print(f"   {p:20s} Bangla {v[0]:.3f} {v[1] if v[1] is None else round(v[1], 3)} | Latin {v[2]:.3f} {v[3] if v[3] is None else round(v[3], 3)}")
json.dump(out, open(f"{a.dir}/script_gap.json", "w"), indent=1)
