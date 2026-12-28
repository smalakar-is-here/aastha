"""Clean rerun, step 5: read the page images of one test block with the production OCR engine.

The generator is deterministic, so the pages are the same ones that block 3001 was built from. The result
{doc_id: text} goes into build_block.py --ocr, which replaces the perfect document text.
Usage: python ocr_block.py --seed 3001 --n 500 --shard 0 --shards 3 --out DIR
"""
import argparse
import base64
import io
import json
import os
import time

os.environ["CUDA_VISIBLE_DEVICES"] = ""
from PIL import Image
from rapidfuzz.distance import Levenshtein

from aastha_ml.document_ai.ocr import ocr_image
from synth_v7 import BenchGenerator

ap = argparse.ArgumentParser()
ap.add_argument("--seed", type=int, required=True)
ap.add_argument("--n", type=int, default=500)
ap.add_argument("--shard", type=int, default=0)
ap.add_argument("--shards", type=int, default=1)
ap.add_argument("--limit", type=int, default=0)
ap.add_argument("--out", required=True)
a = ap.parse_args()
os.makedirs(a.out, exist_ok=True)
docs = [d for c in BenchGenerator(a.seed).dataset(a.n) for d in c.documents][a.shard :: a.shards]
docs = docs[: a.limit] if a.limit else docs
print(len(docs), "pages", flush=True)
text, cer, secs = {}, [], []
for i, d in enumerate(docs, 1):
    t = time.time()
    text[d.doc_id], _ = ocr_image(Image.open(io.BytesIO(base64.b64decode(d.image_b64))), backend="easyocr")
    secs.append(time.time() - t)
    cer.append(Levenshtein.normalized_distance(d.text, text[d.doc_id]))
    if i % 20 == 0 or i == len(docs):
        json.dump({"text": text, "cer": cer, "seconds": secs}, open(f"{a.out}/ocr_{a.seed}_{a.shard}.json", "w", encoding="utf-8"), ensure_ascii=False)
        print(f"{i}/{len(docs)} mean CER {sum(cer) / i:.3f} {sum(secs) / i:.1f}s/page", flush=True)
