"""Clean rerun, step 7: printed bills with a seed that was never used while the bill arithmetic was developed.

The arithmetic check (common/text.py: reconcile_bill) was written while looking at the bills of seed 11, so the
old numbers are development numbers. Here the same renderer draws new bills (seed 2026) and the unchanged
production code reads them with EasyOCR. Every bill has its own seed, so shards can run in parallel.

  python bill_eval.py run --n 40 --shard 0 --shards 3 --out DIR
  python bill_eval.py sum --out DIR
"""
import argparse
import glob
import json
import os
import random
import re
import time

os.environ["CUDA_VISIBLE_DEVICES"] = ""
import eval_ocr as E  # ml/scripts/eval_ocr.py, unchanged
from rapidfuzz.distance import Levenshtein
from scipy.stats import binomtest

F = os.environ.get("AASTHA_FONTS", "/usr/share/fonts/truetype/dejavu")
E.FONT_BN = os.environ.get("AASTHA_FONT_BN", "/work/fonts/extra/NotoSansBengali.ttf")
E.FONT_EN, E.FONT_EN_B = f"{F}/DejaVuSans.ttf", f"{F}/DejaVuSans-Bold.ttf"
SEED, LANGS, QUALITIES = 2026, ("en", "bn"), ("clean", "scan", "photo")


def plain_amount(text):
    """Amount on the last total line as read, digits only: no arithmetic, no repair of lost commas."""
    from aastha_ml.common.text import _TOTAL_LINE, BN_DIGITS

    for ln in reversed(text.splitlines()):
        if _TOTAL_LINE.search(ln):
            runs = re.findall(r"[0-9][0-9,]*", ln.translate(BN_DIGITS))
            vals = [int(x.replace(",", "")) for x in runs if x.replace(",", "")]
            return max(vals) if vals else None
    return None


def need_bangla():
    from PIL import features

    assert features.check("raqm"), "Bangla text needs libraqm/fribidi, otherwise the letters are drawn in the wrong order"


def jobs(n):
    return [(la, q, i) for la in LANGS for q in QUALITIES for i in range(n)]


def page(la, q, i):
    r = random.Random(f"{SEED}-{la}-{q}-{i}")
    lines, truth = E.make_doc(r, la)
    return E.render(r, lines, la, q), lines, truth


def run(a):
    need_bangla()
    texts = {k: v for p in glob.glob(a.texts) for k, v in json.load(open(p, encoding="utf-8")).items()} if a.texts else None
    todo, rows = jobs(a.n)[a.shard :: a.shards][: a.limit or None], []
    for k, (la, q, i) in enumerate(todo, 1):
        img, lines, truth = page(la, q, i)
        t = time.time()
        if texts is None:
            text, conf = E.ocr_image(img, backend="easyocr")
            sec = time.time() - t
        else:  # read elsewhere with the same function (see pages.py)
            text, conf, sec = texts[f"bill_{la}_{q}_{i}"]
        gt, plain = "\n".join(lines), plain_amount(text)
        rows.append({"lang": la, "quality": q, "i": i, "sec": sec, "conf": conf, "cer": Levenshtein.normalized_distance(gt, text),
                     "ocr": E.score(text, truth), "oracle": E.score(gt, truth), "plain_amount": plain == truth["amount"],
                     "plain_oracle": plain_amount(gt) == truth["amount"], "truth": truth, "gt": gt, "text": text})
        if k % 10 == 0 or k == len(todo):
            json.dump(rows, open(f"{a.out}/bills_{a.shard}.json", "w", encoding="utf-8"), ensure_ascii=False)
            print(f"{k}/{len(todo)} {sum(x['sec'] for x in rows) / k:.1f}s/page", flush=True)


def wilson(k, n, z=1.959964):
    p, d = k / n, 1 + z * z / n
    m, h = (p + z * z / (2 * n)) / d, z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / d
    return [m - h, m + h]


def summarise(a):
    rows = [x for p in sorted(glob.glob(f"{a.out}/bills_*.json")) for x in json.load(open(p, encoding="utf-8"))]
    out = {"seed": SEED, "n": len(rows), "sec_per_page": sum(x["sec"] for x in rows) / len(rows), "cells": {}}

    def cell(g):
        n, c = len(g), {}
        c["n"], c["cer"] = n, sum(x["cer"] for x in g) / n
        for k in ("hospital", "amount", "name"):
            s = sum(x["ocr"][k] for x in g)
            c[k], c[f"{k}_ci95"], c[f"{k}_true_text"] = s / n, wilson(s, n), sum(x["oracle"][k] for x in g) / n
        s = sum(x["plain_amount"] for x in g)
        c["amount_plain"], c["amount_plain_ci95"], c["amount_plain_true_text"] = s / n, wilson(s, n), sum(x["plain_oracle"] for x in g) / n
        up, down = sum(x["ocr"]["amount"] and not x["plain_amount"] for x in g), sum(x["plain_amount"] and not x["ocr"]["amount"] for x in g)
        c["fixed"], c["broken"], c["mcnemar_p"] = up, down, float(binomtest(up, up + down).pvalue) if up + down else 1.0
        return c

    for la in LANGS:
        for q in QUALITIES:
            out["cells"][f"{la}/{q}"] = cell([x for x in rows if x["lang"] == la and x["quality"] == q])
        out["cells"][f"{la}/all"] = cell([x for x in rows if x["lang"] == la])
    json.dump(out, open(f"{a.out}/bills_summary.json", "w"), indent=2)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("phase", choices=["run", "sum"])
    ap.add_argument("--n", type=int, default=40)
    ap.add_argument("--shard", type=int, default=0)
    ap.add_argument("--shards", type=int, default=1)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--texts", default="", help="glob of page texts read by kaggle_ocr/run.py")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    (run if a.phase == "run" else summarise)(a)
