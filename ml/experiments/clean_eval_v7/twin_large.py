"""Extra check of the twin test on many more campaigns (not part of the protocol, no test data, nothing is tuned).

In the protocol of the second run, one of five pairs of twins had p = 0.04 (all pages from another hospital / moved
hospital, 210 against 56 campaigns). This script draws many new blocks (seeds 9501 and up) and repeats the twin test with
the eight inputs that come from the checks. Page images are not drawn, because this is slow and the checks do not use
them; the inputs from links are therefore left out. It also lists the mean of every input for both twins.
  python twin_large.py --blocks 60 --out FILE
"""
import argparse
import json
from concurrent.futures import ProcessPoolExecutor

import numpy as np

import build_block  # noqa: F401  (sets one thread per process)


def rows(seed):
    import base64
    import io

    import synth_v7b
    from PIL import Image

    import service_fixes  # noqa: F401
    from aastha_ml.common.schemas import CampaignIn
    from aastha_ml.pipeline import Analyzer

    buf = io.BytesIO()
    Image.new("L", (16, 16), 255).save(buf, format="JPEG")
    blank = base64.b64encode(buf.getvalue()).decode()
    synth_v7b.picture = lambda *x: blank  # same random draws, no drawing
    an, out = Analyzer(use_matcher=False), []
    for c in synth_v7b.BenchGenerator(seed).dataset(1000):
        rec, docs, sig = an.build_record(CampaignIn(**c.to_api()))
        out.append({"faulty": bool(c.faults), "faults": c.faults, "honest": c.honest, "lang": c.language, "link_type": c.link_type,
                    "n_docs": len(c.documents), "signals": {s.code: s.severity for s in sig}, **build_block.evidence(rec.fields, docs)})
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--blocks", type=int, default=60)
    ap.add_argument("--first", type=int, default=9501)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--permutations", type=int, default=100)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    import twin_test
    from risk_eval2 import CHECKS, FEATS, table

    with ProcessPoolExecutor(a.workers) as ex:
        R = [r for x in ex.map(rows, range(a.first, a.first + a.blocks)) for r in x]
    none = np.array([], dtype=np.int32)
    F = table({"n": len(R), "campaigns": R, "ci": none, "cj": none}, np.zeros((0, 5)), 0.8)["F"][:, : len(CHECKS)]
    print(len(R), "campaigns", flush=True)
    pairs = dict(twin_test.TWINS)
    bad, good = pairs["all pages from another hospital / moved hospital"]
    pairs["all pages from another hospital / moved hospital, two pages"] = (lambda r: bad(r) and r["n_docs"] == 2, lambda r: good(r) and r["n_docs"] == 2)
    twin_test.TWINS = pairs
    out = twin_test.twin_test(F, R, FEATS[: len(CHECKS)], permutations=a.permutations, workers=a.workers)
    for n, (p, q) in pairs.items():
        i, j = np.array([bool(r["faults"]) and p(r) for r in R]), np.array([not r["faults"] and q(r) for r in R])
        out[n]["means"] = {f: [round(float(F[i, c].mean()), 4), round(float(F[j, c].mean()), 4)] for c, f in enumerate(CHECKS)}
        v = out[n]
        print(f"{n}: faulty {v['faulty']} honest {v['honest']} AUROC {v['auroc']:.3f} p {v['p']:.3f} guessing {v['guessing_95'][0]:.3f} to {v['guessing_95'][1]:.3f}\n   {v['means']}", flush=True)
    json.dump({"campaigns": len(R), "seeds": [a.first, a.first + a.blocks - 1], "permutations": a.permutations, "twins": out}, open(a.out, "w"), indent=1)
