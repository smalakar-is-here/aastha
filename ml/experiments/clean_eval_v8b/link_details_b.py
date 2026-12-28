"""Version 8, second round: port of clean_eval_v7/link_details.py (a description after the test; nothing is tuned)."""
import argparse
import collections
import itertools
import json
import pickle

import numpy as np

import __main__
import risk_eval4
import synth_v8
from risk_eval4 import REL, decide, link_probs, load, rule_probs

ap = argparse.ArgumentParser()
ap.add_argument("--dir", required=True)
ap.add_argument("--seeds", default="20001-20010")
ap.add_argument("--out", required=True)
a = ap.parse_args()
for n, v in vars(risk_eval4).items():
    if isinstance(v, type):
        setattr(__main__, n, v)  # the models were pickled by risk_eval4.py run as a script
pk = pickle.load(open(f"{a.dir}/risk_models.pkl", "rb"))
cut = json.load(open(f"{a.dir}/risk_protocol.json"))["matcher"]["min_probability"]
synth_v8.B.picture = lambda *x: ""  # the same random draws; the pictures are not needed here
first, last = map(int, a.seeds.split("-"))
related, missed, cols = collections.Counter(), collections.Counter(), collections.defaultdict(list)
for s in range(first, last + 1):
    b, camps = load(a.dir, s), synth_v8.BenchGenerator(s).dataset(1000)
    assert [c.campaign_id for c in camps] == [r["id"] for r in b["campaigns"]]
    share = collections.defaultdict(set)
    for i, c in enumerate(camps):
        for k in [("person", c.person), ("number", c.payment_number), *(("page", d.origin) for d in c.documents)]:
            share[k].add(i)
    cand = set(zip(b["ci"].tolist(), b["cj"].tolist()))
    for i, j in {(max(p), min(p)) for v in share.values() for p in itertools.combinations(sorted(v), 2)}:
        r = synth_v8.relation(camps[i], camps[j])
        related[r] += 1
        missed[r] += (i, j) not in cand
    f = {n: b["X"][:, k] for k, n in enumerate(b["features"])}
    for k, v in {"y": b["y"], "learned": decide(link_probs(pk["matcher"], b), cut), "rules": decide(rule_probs(b), 0.5), **f}.items():
        cols[k].append(np.asarray(v))
C = {k: np.concatenate(v) for k, v in cols.items()}
y, d, name = C["y"], C["min_doc_hamming"], C["name_sim"]
out = {"seeds": [first, last], "related_pairs": dict(related), "missed_by_candidate_search": dict(missed)}
part = lambda m: {"n": int(m.sum()), **{w: (float((C[w][m] == y[m]).mean()) if m.any() else None) for w in ("learned", "rules")}}  # noqa: E731
u, v = REL.index("document_reuse"), REL.index("payment_redirect")
out["document_reuse_by_distance"] = {"0-24": part((y == u) & (d <= 24)), "25-48": part((y == u) & (d > 24) & (d <= 48)), "49-256": part((y == u) & (d > 48))}
out["payment_redirect_by_name"] = {"same (similarity 0.9 or more)": part((y == v) & (name >= 0.9)), "0.6 to 0.9": part((y == v) & (name < 0.9) & (name >= 0.6)), "below 0.6": part((y == v) & (name < 0.6))}
out["false_reports"] = {}
for w in ("learned", "rules"):
    for r, k in (("document_reuse", u), ("payment_redirect", v)):
        m = (C[w] == k) & (y != k)
        out["false_reports"][f"{w}/{r}"] = {"n": int(m.sum()), "true_relation": {REL[t]: int(n) for t, n in zip(*np.unique(y[m], return_counts=True))},
                                            **({"distance_quartiles": np.percentile(d[m], [25, 50, 75]).tolist(), "share_with_distance_22_or_more": float((d[m] >= 22).mean()),
                                                "share_same_hospital": float(C["same_hospital"][m].mean()), "share_same_illness": float(C["same_diagnosis"][m].mean()),
                                                "name_similarity_median": float(np.median(name[m]))} if m.any() else {})}
none = y == 0
out["unrelated_pairs"] = {"n": int(none.sum()), "distance_24_or_less": int((none & (d <= 24)).sum()), "distance_10_or_less": int((none & (d <= 10)).sum())}
json.dump(out, open(a.out, "w"), indent=1)
print(json.dumps(out, indent=1))
