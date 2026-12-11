"""Real handwritten prescription words (Bangladeshi doctors): EasyOCR raw vs lexicon-snapped.

Datasets (VM ~/AASTHA/data/external): doctors_handwritten_prescription_bd (78 medicines), rxhandbd (1,559 words).
Lexicon = all medicine names in the dataset's TRAIN labels (a real deployment would use a BD drug list).
Usage (VM):  python scripts/eval_handwriting.py --out ~/AASTHA/results/handwriting_easyocr
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image
from rapidfuzz import fuzz, process
from rapidfuzz.distance import Levenshtein

EXT = Path("~/AASTHA/data/external").expanduser()
DHP = EXT / "doctors_handwritten_prescription_bd/extracted/Doctor’s Handwritten Prescription BD dataset"
SETS = {
    "doctors_handwritten_bd": dict(test=DHP / "Testing/testing_labels.csv", img_dir=DHP / "Testing/testing_words",
                                   train=DHP / "Training/training_labels.csv", img_col="IMAGE", label_col="MEDICINE_NAME"),
    "rxhandbd": dict(test=EXT / "rxhandbd/extracted/Test_Labels.csv", img_dir=EXT / "rxhandbd/extracted/Test_Set",
                     train=EXT / "rxhandbd/extracted/Train_Label.csv", img_col="Images", label_col="Text"),
}


def snap(text: str, lexicon: list[str]) -> str:
    best = process.extractOne(text.lower(), lexicon, scorer=fuzz.ratio)
    return best[0] if best else text


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    out = Path(a.out).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    import easyocr
    import torch
    reader = easyocr.Reader(["en"], gpu=torch.cuda.is_available(), download_enabled=False, verbose=False)

    summary, examples = {}, {}
    for name, s in SETS.items():
        test = pd.read_csv(s["test"])
        if a.limit:
            test = test.head(a.limit)
        lexicon = sorted({str(x).lower() for x in pd.read_csv(s["train"])[s["label_col"]].dropna()})
        raw_ok = snap_ok = 0
        cers, ex = [], []
        for row in test.itertuples(index=False):
            img = np.array(Image.open(s["img_dir"] / getattr(row, s["img_col"])).convert("RGB"))
            res = reader.recognize(img)
            text = " ".join(t for _, t, _ in res).strip()
            gt = str(getattr(row, s["label_col"])).lower()
            snapped = snap(text, lexicon)
            raw_ok += text.lower() == gt
            snap_ok += snapped == gt
            cers.append(Levenshtein.normalized_distance(text.lower(), gt))
            if len(ex) < 15:
                ex.append({"gt": gt, "ocr": text, "snapped": snapped})
        n = len(test)
        summary[name] = {"n": n, "lexicon_size": len(lexicon), "raw_exact": round(raw_ok / n, 3),
                         "raw_cer": round(float(np.mean(cers)), 3), "lexicon_snapped_exact": round(snap_ok / n, 3)}
        examples[name] = ex
        print(name, summary[name], flush=True)
    (out / "metrics.json").write_text(json.dumps({"summary": summary, "examples": examples}, indent=2, ensure_ascii=False))
    rep = "# Handwritten prescription words: EasyOCR english_g2\n\n| dataset | n | lexicon | raw exact | raw CER | lexicon-snapped exact |\n|---|---|---|---|---|---|\n"
    rep += "\n".join(f"| {k} | {v['n']} | {v['lexicon_size']} | {v['raw_exact']} | {v['raw_cer']} | {v['lexicon_snapped_exact']} |"
                     for k, v in summary.items())
    (out / "report.md").write_text(rep + "\n", encoding="utf-8")
    print(rep)


if __name__ == "__main__":
    main()
