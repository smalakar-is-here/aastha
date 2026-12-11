"""OCR benchmark: render realistic hospital documents (Bangla and English) with known fields,
degrade them like phone photos / screenshots, run OCR -> field extraction, and score.

Usage (VM):  python scripts/eval_ocr.py --n 60 --backend easyocr --out ~/AASTHA/results/ocr_easyocr
Metrics: character error rate (CER) per document, and field accuracy (hospital, amount, patient name)
from OCR text vs ground truth. Also reports the same extraction on the clean text (upper bound).
"""
from __future__ import annotations

import argparse
import io
import json
import random
import re
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont
from rapidfuzz.distance import Levenshtein

from aastha_ml.common.names import name_similarity
from aastha_ml.document_ai.extract import extract_fields
from aastha_ml.document_ai.ocr import ocr_image
from aastha_ml.synth.generator import FIRST_BN, FIRST_EN, HOSP_BN, ILLNESS, LAST_BN, LAST_EN, lakh_fmt
from aastha_ml.document_ai.gazetteer import HOSPITALS

FONT_BN = str(Path("~/AASTHA/data/fonts/NotoSansBengali.ttf").expanduser())
FONT_EN = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_EN_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
BN = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")
ITEMS_BN = {"chronic kidney disease": ["কিডনি প্রতিস্থাপন", "ডায়ালাইসিস", "ওষুধ"],
            "cancer": ["কেমোথেরাপি", "পেট-সিটি স্ক্যান", "ওষুধ"],
            "heart disease": ["বাইপাস সার্জারি", "আইসিইউ", "এনজিওগ্রাম"],
            "thalassemia": ["রক্ত সঞ্চালন", "আয়রন চিলেশন", "পরীক্ষা"],
            "liver disease": ["লিভার পরীক্ষা", "এন্ডোস্কপি", "ওষুধ"],
            "accident injury": ["অর্থোপেডিক সার্জারি", "ইমপ্ল্যান্ট", "ফিজিওথেরাপি"],
            "brain disease": ["নিউরোসার্জারি", "এমআরআই", "আইসিইউ"]}


def make_doc(r: random.Random, lang: str) -> tuple[list[str], dict]:
    hosp = r.choice(list(HOSPITALS))
    first, last = r.choice(FIRST_EN), r.choice(LAST_EN)
    ill = r.choice(list(ILLNESS))
    total = r.randrange(*ILLNESS[ill][2], 5000)
    parts = sorted(r.sample(range(1, total // 1000), 2))
    amounts = [p * 1000 for p in (parts[0], parts[1] - parts[0], total // 1000 - parts[1])]
    if lang == "en":
        lines = [hosp, "COST ESTIMATE", f"Patient Name: {first} {last}", f"Age: {r.randrange(5, 75)}  Date: {r.randrange(1, 29):02d}/{r.randrange(1, 13):02d}/2026"]
        lines += [f"{it}: Tk {lakh_fmt(a)}" for it, a in zip(ILLNESS[ill][3], amounts)] + [f"Total: Tk {lakh_fmt(total)}"]
        truth = {"hospital": hosp, "amount": total, "name": f"{first} {last}"}
    else:
        name = f"{FIRST_BN[first]} {LAST_BN[last]}"
        lines = [HOSP_BN[hosp], "খরচের হিসাব", f"রোগীর নাম: {name}", f"বয়স: {str(r.randrange(5, 75)).translate(BN)}"]
        lines += [f"{it}: {lakh_fmt(a).translate(BN)} টাকা" for it, a in zip(ITEMS_BN[ill], amounts)]
        lines += [f"মোট: {lakh_fmt(total).translate(BN)} টাকা"]
        truth = {"hospital": hosp, "amount": total, "name": name}
    return lines, truth


_BN_RUN = re.compile(r"([ঀ-৿]+(?:[ ঀ-৿]*[ঀ-৿])?)")


def draw_mixed(d: ImageDraw.ImageDraw, x: int, y: int, text: str, f_bn, f_lat) -> None:
    """Noto Sans Bengali has no ':' or ',' glyphs (they render as tofu boxes). Draw Bangla runs with
    the Bengali font and everything else (punctuation, Latin) with DejaVu, like real printed bills."""
    for part in _BN_RUN.split(text):
        if not part:
            continue
        font = f_bn if _BN_RUN.fullmatch(part) else f_lat
        d.text((x, y), part, fill=(15, 15, 15), font=font)
        x += int(font.getlength(part))


def mixed_len(text: str, f_bn, f_lat) -> int:
    return sum(int((f_bn if _BN_RUN.fullmatch(p) else f_lat).getlength(p)) for p in _BN_RUN.split(text) if p)


def render(r: random.Random, lines: list[str], lang: str, quality: str) -> Image.Image:
    fb = ImageFont.truetype(FONT_BN, 30)
    fe, feb = ImageFont.truetype(FONT_EN, 28), ImageFont.truetype(FONT_EN_B, 34)
    fonts = [fb if lang == "bn" else (feb if i == 0 else fe) for i in range(len(lines))]
    fe_bn = ImageFont.truetype(FONT_EN, 30)  # Latin/punctuation companion for Bangla lines
    W = max(900, 80 + max(mixed_len(ln, fb, fe_bn) if lang == "bn" else int(f.getlength(ln))
                          for f, ln in zip(fonts, lines)))  # never clip long hospital names
    H = 120 + 60 * len(lines)
    img = Image.new("RGB", (W, H), (252, 252, 248))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 10], fill=tuple(r.randrange(30, 180) for _ in range(3)))
    y = 30
    for i, ln in enumerate(lines):
        if lang == "bn":
            draw_mixed(d, 40, y, ln, fb, fe_bn)
        else:
            d.text((40, y), ln, fill=(15, 15, 15), font=fonts[i])
        y += 60
    if quality == "clean":
        return img
    # phone-photo style degradation
    img = img.rotate(r.uniform(-2.5, 2.5), expand=True, fillcolor=(235, 235, 230))
    img = img.filter(ImageFilter.GaussianBlur(r.uniform(0.3, 1.0 if quality == "photo" else 0.5)))
    if quality == "photo":
        img = img.resize((int(img.width * 0.7), int(img.height * 0.7)))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=r.randrange(45, 80))
    return Image.open(buf).convert("RGB")


def score(text: str, truth: dict) -> dict:
    f = extract_fields(text)
    return {"hospital": f.hospital == truth["hospital"],
            "amount": bool(f.amount_bdt) and abs(f.amount_bdt - truth["amount"]) < 1,
            "name": name_similarity(f.patient_name, truth["name"]) >= 0.85}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=60, help="documents per language x quality")
    ap.add_argument("--backend", default="easyocr")
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--out", required=True)
    ap.add_argument("--langs", default="en,bn")
    a = ap.parse_args()
    out = Path(a.out).expanduser()
    (out / "samples").mkdir(parents=True, exist_ok=True)
    r = random.Random(a.seed)
    rows, t0 = [], time.time()
    for lang in a.langs.split(","):
        for quality in ("clean", "scan", "photo"):
            for i in range(a.n):
                lines, truth = make_doc(r, lang)
                img = render(r, lines, lang, quality)
                if i < 2:
                    img.save(out / "samples" / f"{lang}_{quality}_{i}.jpg")
                gt = "\n".join(lines)
                text, conf = ocr_image(img, backend=a.backend)
                rows.append({"lang": lang, "quality": quality, "conf": conf,
                             "cer": Levenshtein.normalized_distance(gt, text),
                             "ocr": score(text, truth), "oracle": score(gt, truth),
                             "gt": gt, "text": text})
    secs = time.time() - t0
    summary = {}
    for lang in a.langs.split(","):
        for quality in ("clean", "scan", "photo"):
            g = [x for x in rows if x["lang"] == lang and x["quality"] == quality]
            summary[f"{lang}/{quality}"] = {
                "n": len(g), "cer": round(sum(x["cer"] for x in g) / len(g), 3),
                **{f"ocr_{k}": round(sum(x["ocr"][k] for x in g) / len(g), 3) for k in ("hospital", "amount", "name")},
                **{f"oracle_{k}": round(sum(x["oracle"][k] for x in g) / len(g), 3) for k in ("hospital", "amount", "name")},
            }
    meta = {"backend": a.backend, "seed": a.seed, "docs": len(rows), "sec_per_doc": round(secs / len(rows), 2)}
    (out / "metrics.json").write_text(json.dumps({"meta": meta, "summary": summary}, indent=2, ensure_ascii=False))
    with (out / "rows.jsonl").open("w", encoding="utf-8") as f:
        for x in rows:
            f.write(json.dumps(x, ensure_ascii=False) + "\n")
    hdr = "| lang/quality | CER | hospital | amount | name | (oracle h/a/n) |\n|---|---|---|---|---|---|"
    body = "\n".join(f"| {k} | {v['cer']} | {v['ocr_hospital']} | {v['ocr_amount']} | {v['ocr_name']} | "
                     f"{v['oracle_hospital']}/{v['oracle_amount']}/{v['oracle_name']} |" for k, v in summary.items())
    rep = f"# OCR benchmark: {a.backend}\n\n{meta}\n\n{hdr}\n{body}\n"
    (out / "report.md").write_text(rep, encoding="utf-8")
    print(rep)


if __name__ == "__main__":
    main()
