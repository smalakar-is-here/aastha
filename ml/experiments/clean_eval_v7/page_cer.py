"""Clean rerun, helper for step 5: how well were the campaign pages read?

Compares the OCR text of the pages (kaggle_ocr/run.py) with the text that was printed on them.
Usage: python page_cer.py --seed 7001 --n 500 --texts 'GLOB' --out FILE   (first run: --gen synth_v7 --seed 3001)
"""
import argparse
import glob
import importlib
import json

import numpy as np
from rapidfuzz.distance import Levenshtein

ap = argparse.ArgumentParser()
ap.add_argument("--seed", type=int, default=3001)
ap.add_argument("--n", type=int, default=500)
ap.add_argument("--gen", default="synth_v7b", help="synth_v7 (first run) or synth_v7b")
ap.add_argument("--texts", required=True)
ap.add_argument("--out", required=True)
a = ap.parse_args()
read = {}
for p in sorted(glob.glob(a.texts)):
    read.update({k[4:]: v[0] for k, v in json.load(open(p, encoding="utf-8")).items() if k.startswith("doc_")})
squash = lambda s: " ".join(s.split())  # noqa: E731  line breaks and repeated spaces do not count
docs = [d for c in importlib.import_module(a.gen).BenchGenerator(a.seed).dataset(a.n) for d in c.documents]
cer = np.array([Levenshtein.distance(squash(d.text), squash(read[d.doc_id])) / max(1, len(squash(d.text))) for d in docs])
out = {"campaigns": a.n, "pages": len(docs), "cer_mean": float(cer.mean()), "cer_median": float(np.median(cer)), "cer_p90": float(np.percentile(cer, 90)), "cer_max": float(cer.max())}
json.dump(out, open(a.out, "w"), indent=2)
print(out)
