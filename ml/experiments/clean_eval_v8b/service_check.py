"""Does the service with AASTHA_ENGINE=evaluated give the answers of the evaluation? Runs block 20001 through Analyzer.analyze.

Block 20001 is one of the ten test blocks. Nothing is chosen here: the evaluation was finished before the engine was installed.
  python service_check.py --pkl risk_models.pkl --protocol risk_protocol.json --blocks DIR --n 1000 --out service_check.json
"""
import argparse
import json
import pickle
import sys

import numpy as np
import risk_eval4 as E
import synth_v8 as G

for k in ("Trees", "SignedLogit", "Fixed", "Stack"):
    setattr(sys.modules["__main__"], k, getattr(E, k))
from aastha_ml.common.schemas import CampaignIn  # noqa: E402
from aastha_ml.pipeline import Analyzer  # noqa: E402

ap = argparse.ArgumentParser()
for o in ("--pkl", "--protocol", "--blocks", "--out"):
    ap.add_argument(o, required=True)
ap.add_argument("--n", type=int, default=1000)
a = ap.parse_args()
pk, prot = pickle.load(open(a.pkl, "rb")), json.load(open(a.protocol))
b, cut = E.load(a.blocks, 20001), prot["matcher"]["min_probability"]
P = E.link_probs(pk["matcher"], b)
t = E.table(b, P, cut)
want = pk["models"]["xgb_mono"].score(t)
k = E.decide(P, cut)
c = prot["three_way_cutoffs"]["0.05"]
route = lambda s, g: "low" if s < c[g][0] else "high" if s > c[g][1] else "review"  # noqa: E731
an, got, same_route, same_links = Analyzer(engine="evaluated"), [], [], []
for i, camp in enumerate(G.BenchGenerator(20001, prevalence=0.4, noise=1.0).dataset(1000)[: a.n]):
    r = an.analyze(CampaignIn(**camp.to_api()))
    assert r.campaign_id == b["campaigns"][i]["id"]
    got.append(r.risk_score)
    same_route.append(r.risk_level.name == route(want[i], E.script(b["campaigns"][i])))
    same_links.append(sorted(m.relation for m in r.case_matches) == sorted(E.REL[x] for x in k[b["ci"] == i] if x))
d = np.abs(np.array(got) - want[: a.n])
out = {"block": 20001, "campaigns": a.n, "largest_difference_of_scores": float(d.max()), "scores_equal_to_three_digits": int((d <= 0.0005 + 1e-6).sum()), "same_route": int(sum(same_route)),
       "same_links": int(sum(same_links)), "recall_at_5_percent_false_alarms": E.recall_at(t["y"], want), "of_the_service": E.recall_at(t["y"][: a.n], np.array(got)), "versions": an.versions}
json.dump(out, open(a.out, "w"), indent=1)
print(json.dumps(out, indent=1))
