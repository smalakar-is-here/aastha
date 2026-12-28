"""Clean rerun, helper for steps 5 and 7: write the page images to disk so that another machine can read them.

The pages are drawn here (same generators, same seeds); kaggle_ocr/run.py reads them with the unchanged production
OCR function. The texts come back as {page name: [text, confidence, seconds]} and go into
bill_eval.py --texts and build_block.py --ocr. The true text never leaves this machine.
Usage: python pages.py --bills 40 --seed 3001 --n 500 --gen synth_v7 --out DIR   (first run and the 240 bills)
       python pages.py --bills 0 --seed 7001 --n 500 --out DIR                  (second run)
"""
import argparse
import base64
import importlib
import os
import random

import bill_eval as B

ap = argparse.ArgumentParser()
ap.add_argument("--bills", type=int, default=40)
ap.add_argument("--seed", type=int, default=3001)
ap.add_argument("--n", type=int, default=500)
ap.add_argument("--gen", default="synth_v7b", help="synth_v7 (first run) or synth_v7b")
ap.add_argument("--out", required=True)
a = ap.parse_args()
os.makedirs(a.out, exist_ok=True)
B.need_bangla()
k = 0
for la, q, i in B.jobs(a.bills):
    B.page(la, q, i)[0].save(f"{a.out}/bill_{la}_{q}_{i}.png")
    k += 1
docs = [d for c in importlib.import_module(a.gen).BenchGenerator(a.seed).dataset(a.n) for d in c.documents]
for d in docs:
    raw = base64.b64decode(d.image_b64)
    ext = "png" if raw[:4] == b"\x89PNG" else "jpg"
    open(f"{a.out}/doc_{d.doc_id}.{ext}", "wb").write(raw)
print(f"{k} bills, {len(docs)} documents of {a.n} campaigns")
