"""Scores the acceptance of the test words, once.   python score.py read.json <Test_Labels.csv> out.json"""
import json, os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vsca as V
R, out = json.load(open(sys.argv[1])), {}
assert not os.path.exists(sys.argv[3]), "already scored"
t = pd.read_csv(sys.argv[2]).dropna(); gold = {"test/" + a: V.C.norm(b) for a, b in t.itertuples(index=False)}
train = {V.C.norm(b) for b in pd.read_csv(sys.argv[2].replace("Test_Labels", "Train_Label")).dropna().iloc[:, 1]}
rng = np.random.default_rng(9)
for name, r in R["sets"].items():
    if name.endswith("/readings"): continue
    s, lab = name.split("/"); q = R["sets"][s + "/readings"]; keys = list(q); assert len(keys) == len(gold) == 1115
    ok = np.array([(q[k] == gold[k]) if lab == "exact" else V.canon(q[k]) == V.canon(gold[k]) for k in keys]); new = np.array([gold[k] not in train for k in keys])
    boot = rng.integers(0, len(ok), (5000, len(ok)))
    e = {"accuracy": ok.mean(), "new": new.mean(), "share_estimated": r["share"], "gap": r["gap"], "aurc": {"confidence": V.aurc(ok, np.array(r["confidence"])), "score": V.aurc(ok, np.array(r["score"]))}, "rules": {}}
    print(f"== {name}: right {100*ok.mean():.1f}%, new words {new.mean():.3f}, estimated {r['share']:.3f}, AURC {e['aurc']['confidence']:.3f} / {e['aurc']['score']:.3f}")
    for tg, rules in r["rules"].items():
        for n, a in rules.items():
            a = np.array(a, bool); k, m = int(ok[a].sum()), int(a.sum())
            b = [ok[i][a[i]].mean() if a[i].any() else np.nan for i in boot] if m else [np.nan]
            e["rules"].setdefault(n, {})[tg] = dict(right=k, accepted=m, lo=float(np.nanpercentile(b, 2.5)), hi=float(np.nanpercentile(b, 97.5)), new_accepted=int((a & new).sum()), new_right=int((a & new & ok).sum()))
            print(f"   {tg} {n:26s} accepts {m:4d} ({100*m/1115:4.1f}%)  right {100*k/max(m,1):5.1f}% [{100*np.nanpercentile(b,2.5):.1f}, {100*np.nanpercentile(b,97.5):.1f}]")
    out[name] = e
json.dump(out, open(sys.argv[3], "w"), indent=1, default=float)
