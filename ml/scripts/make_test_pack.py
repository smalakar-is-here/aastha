"""Build the demo/test pack: files a person can upload to the service, each with its expected result.

Writes into src/aastha_ml/demo/samples/ (shipped inside the image, shown as clickable examples in /demo):
  bills/        printed cost estimates rendered like eval_ocr.py (en/bn x clean/scan/photo), truth in manifest
  handwriting/  real test-set images: medicine-name crops (Doctor's Handwritten Prescription BD) and
                prescription words (RxHandBD); never seen in training
  manifest.json expected values for every file, plus 3 appeal scenarios (appeal text + bill)

Usage (on the H200, which has the fonts and datasets):
  python scripts/make_test_pack.py --data ~/AASTHA/data/external --out src/aastha_ml/demo/samples
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from eval_ocr import ITEMS_BN, make_doc, render  # noqa: E402

from aastha_ml.synth.generator import ILLNESS, lakh_fmt  # noqa: E402

DHP = "doctors_handwritten_prescription_bd/extracted/Doctor’s Handwritten Prescription BD dataset/Testing"
RX = "rxhandbd/extracted"


def illness_of(lines: list[str]) -> str:
    joined = "\n".join(lines)
    for ill, (_en, _bn, _rng, items) in ILLNESS.items():
        if items[0] in joined or (ill in ITEMS_BN and ITEMS_BN[ill][0] in joined):
            return ill
    raise ValueError("illness not found")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=2026)
    a = ap.parse_args()
    data, out = Path(a.data).expanduser(), Path(a.out)
    shutil.rmtree(out, ignore_errors=True)
    (out / "bills").mkdir(parents=True)
    (out / "handwriting").mkdir()
    r = random.Random(a.seed)
    man: dict = {"bills": [], "medicine_crops": [], "word_crops": [], "scenarios": []}

    bills = {}
    for lang in ("en", "bn"):
        for q in ("clean", "scan", "photo"):
            lines, truth = make_doc(r, lang)
            truth["diagnosis"] = illness_of(lines)
            name = f"bill_{lang}_{q}.jpg"
            render(r, lines, lang, q).save(out / "bills" / name, quality=90)
            man["bills"].append({"file": f"bills/{name}", "lang": lang, "quality": q, "expected": truth})
            bills[(lang, q)] = truth

    # appeal scenarios: appeal text + one of the bills above, with the outcome a verifier should see
    b = bills[("en", "clean")]
    man["scenarios"].append({
        "name": "consistent appeal (expect Low)", "bill": "bills/bill_en_clean.jpg", "payment": "01712345678",
        "text": f"My father {b['name']} is admitted at {b['hospital']} for {ILLNESS[b['diagnosis']][0]}. "
                f"The hospital estimate is Tk {lakh_fmt(b['amount'])}. Please help us. bKash 01712345678",
        "expect": "Low risk, no warning signals"})
    b = bills[("bn", "scan")]
    infl = b["amount"] * 3
    man["scenarios"].append({
        "name": "inflated amount (expect High)", "bill": "bills/bill_bn_scan.jpg", "payment": "01898765432",
        "text": f"আমার ভাই {b['name']} {ILLNESS[b['diagnosis']][1]} এর জন্য হাসপাতালে ভর্তি। "
                f"চিকিৎসায় মোট {lakh_fmt(infl)} টাকা লাগবে। দয়া করে সাহায্য করুন। বিকাশ 01898765432",
        "expect": "AMOUNT_EXCEEDS_EVIDENCE: appeal asks ~3x what the bill shows"})
    b = bills[("en", "photo")]
    other = next(x["expected"]["hospital"] for x in man["bills"] if x["expected"]["hospital"] != b["hospital"])
    man["scenarios"].append({
        "name": "wrong hospital (expect Review/High)", "bill": "bills/bill_en_photo.jpg", "payment": "01555000111",
        "text": f"amar maa {b['name']} ke {other} e vorti kora hoyeche, {ILLNESS[b['diagnosis']][0]} lagbe. "
                f"Total Tk {lakh_fmt(b['amount'])} dorkar. Nagad 01555000111",
        "expect": f"HOSPITAL_MISMATCH: appeal says {other}, bill says {b['hospital']}"})

    with open(data / DHP / "testing_labels.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    seen = set()
    for row in r.sample(rows, len(rows)):
        if row["MEDICINE_NAME"] in seen:
            continue
        seen.add(row["MEDICINE_NAME"])
        name = f"medicine_{row['MEDICINE_NAME']}.png"
        shutil.copy(data / DHP / "testing_words" / row["IMAGE"], out / "handwriting" / name)
        man["medicine_crops"].append({"file": f"handwriting/{name}", "mode": "medicine",
                                      "expected": row["MEDICINE_NAME"], "generic": row["GENERIC_NAME"]})
        if len(seen) == 8:
            break

    with open(data / RX / "Test_Labels.csv", encoding="utf-8") as f:
        rows = [x for x in csv.DictReader(f) if x["Text"].isalpha() and len(x["Text"]) >= 5]
    for row in r.sample(rows, 6):
        name = f"word_{row['Text']}.jpg"
        shutil.copy(data / RX / "Test_Set" / row["Images"], out / "handwriting" / name)
        man["word_crops"].append({"file": f"handwriting/{name}", "mode": "word", "expected": row["Text"]})

    (out / "manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: len(v) for k, v in man.items()}), "->", out)


if __name__ == "__main__":
    main()
