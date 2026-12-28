"""Paper version 8: read the pages of the first --n campaigns of a test block with the OCR of the service (EasyOCR), one page per process.

  python read_pages.py --seed 20001 --n 500 --out texts.json      -> {"text": {doc_id: text}, "cer": [...], ...}
"""
import argparse, base64, io, json, os, time
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from PIL import Image
from rapidfuzz.distance import Levenshtein
from synth_v8 import BenchGenerator
from aastha_ml.document_ai.ocr import ocr_image

sq = lambda s: " ".join(s.split())  # noqa: E731  line breaks and repeated spaces do not count


def read(raw):
    return ocr_image(Image.open(io.BytesIO(base64.b64decode(raw))), backend="easyocr")[0]


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--seed", type=int); ap.add_argument("--n", type=int); ap.add_argument("--jobs", type=int, default=4); ap.add_argument("--out"); a = ap.parse_args()
    docs = [d for c in BenchGenerator(a.seed, prevalence=0.4, noise=1.0).dataset(a.n) for d in c.documents]
    print(len(docs), "pages", flush=True)
    text, cer, t0 = {}, [], time.time()
    with ProcessPoolExecutor(a.jobs) as ex:
        for i, (d, s) in enumerate(zip(docs, ex.map(read, [d.image_b64 for d in docs])), 1):
            text[d.doc_id] = s
            cer.append(Levenshtein.distance(sq(d.text), sq(s)) / max(1, len(sq(d.text))))
            if i % 50 == 0:
                print(f"{i}/{len(docs)} pages, mean CER {np.mean(cer):.4f}, {(time.time() - t0) / i:.2f} s per page", flush=True)
    c = np.array(cer)
    json.dump({"text": text, "page_cer": {"campaigns": a.n, "pages": len(docs), "cer_mean": float(c.mean()), "cer_median": float(np.median(c)), "cer_p90": float(np.percentile(c, 90)), "cer_max": float(c.max())}}, open(a.out, "w", encoding="utf-8"), ensure_ascii=False)
