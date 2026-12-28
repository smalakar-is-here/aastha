"""The rules of version 0.5.0 on new development campaigns (seeds 32001-32006): which honest ones do they touch?"""
import collections
import os
import sys
from multiprocessing import Pool

os.environ.update(OMP_NUM_THREADS="1", AASTHA_OCR_BACKEND="none", AASTHA_NER="0", CUDA_VISIBLE_DEVICES="")
sys.path.insert(0, "/work/code")
import synth_v8 as G
from aastha_ml.common.schemas import CampaignIn
from aastha_ml.pipeline import Analyzer
from aastha_ml.risk.scorer import nothing_to_check

G.B.picture = lambda *x: ""


def run(seed):
    an, out = Analyzer(use_matcher=False), []
    for c in G.BenchGenerator(seed, prevalence=0.4, noise=1.0).dataset(1000):
        rec, docs, _ = an.build_record(CampaignIn(**(c.to_api() | {"images": []})))
        out.append((bool(c.faults), str(c.link_type), bool(an.registry.copies(rec)), nothing_to_check(docs)))
        an.registry.add(rec, [])
    return out


if __name__ == "__main__":
    rows = [r for b in Pool(6).map(run, range(32001, 32007)) for r in b]
    print(len(rows), "campaigns,", sum(not r[0] for r in rows), "honest")
    for k, name in ((2, "copied appeal"), (3, "nothing found in the documents")):
        print(name, {("faulty " if f else "honest ") + t: n for (f, t), n in collections.Counter((r[0], r[1]) for r in rows if r[k]).items()})
