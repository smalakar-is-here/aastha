"""Which form of the rule "same text, other payment number"? Development campaigns only (seeds 31001-31006, never used before)."""
import collections, json, os, sys
from multiprocessing import Pool
os.environ.update(OMP_NUM_THREADS="1", AASTHA_OCR_BACKEND="none", AASTHA_NER="0", CUDA_VISIBLE_DEVICES="")
sys.path.insert(0, "/work/code")
import synth_v8 as G
from rapidfuzz import fuzz
from aastha_ml.case_linking.registry import _text_key
from aastha_ml.common.schemas import CampaignIn
from aastha_ml.pipeline import Analyzer
G.B.picture = lambda *x: ""

def run(seed):
    camps = G.BenchGenerator(seed, prevalence=0.4, noise=1.0).dataset(1000)
    an, seen, out = Analyzer(use_matcher=False), [], []
    for i, c in enumerate(camps):
        rec, _, _ = an.build_record(CampaignIn(**(c.to_api() | {"images": []})))
        k, pay = _text_key(rec.text), rec.fields.phone_hmac
        hits = {"exact": 0, "0.97": 0, "0.92": 0}
        ex = None
        for k2, pay2, j in seen:
            if pay and pay2 and pay != pay2:
                s = 1.0 if k == k2 else fuzz.ratio(k, k2) / 100
                for n, t in (("exact", 1.0), ("0.97", .97), ("0.92", .92)):
                    if s >= t:
                        hits[n] += 1
                        if n == "0.92" and not c.faults and ex is None: ex = (s, rec.text[:160], camps[j].text[:160])
        seen.append((k, pay, i))
        out.append((bool(c.faults), c.link_type, len(k), hits, ex))
    return out

if __name__ == "__main__":
    rows = [r for b in Pool(6).map(run, range(31001, 31007)) for r in b]
    print("campaigns", len(rows), "honest", sum(not r[0] for r in rows), "text length min/median", min(r[2] for r in rows), sorted(r[2] for r in rows)[len(rows)//2])
    lt = collections.Counter((r[1], r[0]) for r in rows)
    print("link types (type, faulty):", dict(lt))
    for n in ("exact", "0.97", "0.92"):
        h = collections.Counter((r[1], r[0]) for r in rows if r[3][n])
        print(n, "honest flagged", sum(v for (l, f), v in h.items() if not f), "| by type", dict(h))
    for r in [r for r in rows if r[4]][:4]: print(r[1], r[4])
