"""Version 0.5.0: effect of the fixed rules on the ten test blocks of paper version 8, through the service with pictures. Nothing is chosen here."""
import collections, json, os, sys
from multiprocessing import Pool
os.environ.update(OMP_NUM_THREADS="1", AASTHA_OCR_BACKEND="none", AASTHA_NER="0", CUDA_VISIBLE_DEVICES="")
sys.path.insert(0, "/work/code")
import synth_v8 as G
from aastha_ml.common.schemas import CampaignIn
from aastha_ml.pipeline import Analyzer

def run(seed):
    an, out, last = Analyzer(engine="evaluated"), [], []
    route = an.engine.route
    an.engine.route = lambda s, t: last.append(route(s, t)) or last[-1]
    for c in G.BenchGenerator(seed, prevalence=0.4, noise=1.0).dataset(1000):
        r = an.analyze(CampaignIn(**c.to_api()))
        out.append((seed, c.campaign_id, bool(c.faults), c.link_type, r.risk_score, last[-1].name, r.risk_level.name, sorted({s.code for s in r.signals} & {"COPIED_APPEAL","NOTHING_FOUND_IN_DOCS","NO_EVIDENCE","DOC_EDITED"})))
    return out

if __name__ == "__main__":
    rows = [r for b in Pool(6).imap(run, range(20001, 20011)) for r in b]
    N = collections.Counter(r[2] for r in rows)
    res = {"campaigns": len(rows), "faulty": N[True], "honest": N[False]}
    for f, n in ((True, "faulty"), (False, "honest")):
        g = [r for r in rows if r[2] == f]
        res[n + "_levels_models_only"] = dict(collections.Counter(r[5] for r in g))
        res[n + "_levels_with_rule"] = dict(collections.Counter(r[6] for r in g))
        res[n + "_with_signal"] = {k: dict(collections.Counter(str(r[3]) for r in g if k in r[7])) for k in ("COPIED_APPEAL", "NOTHING_FOUND_IN_DOCS", "NO_EVIDENCE", "DOC_EDITED")}
        res[n + "_low_to_review"] = dict(collections.Counter(str(r[3]) for r in g if r[5] != r[6]))
    h = sorted((r[4] for r in rows if not r[2]), reverse=True); cut = h[int(0.05 * len(h))]
    res["recall_at_5_percent_false_alarms_from_scores"] = sum(r[4] > cut for r in rows if r[2]) / N[True]
    print(json.dumps(res, indent=1))
