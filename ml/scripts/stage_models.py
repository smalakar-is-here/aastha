"""Collect fine-tuned checkpoints into one serving folder (run on the VM, then copy to ml/models/ or mount in Docker).

  python scripts/stage_models.py --ckpt ~/AASTHA/checkpoints --data ~/AASTHA/data/external --out ~/AASTHA/models

Layout produced:
  hw_medicine_cls/{model.pt, meta.json}     classes + brand->generic map + test metrics
  trocr_rxhand/{...hf files, lexicon.json}  lexicon = RxHandBD train words + DHP brand/generic names
  ner_banglabert/{...hf files}
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import shutil

import pandas as pd
import torch


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", required=True)
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    # medicine classifier
    dst = os.path.join(a.out, "hw_medicine_cls"); os.makedirs(dst, exist_ok=True)
    ck = torch.load(os.path.join(a.ckpt, "hw_cls_dhp_full/hw_cls_dhp_convnext_tiny.pt"), map_location="cpu", weights_only=False)
    tr = pd.read_csv(glob.glob(os.path.join(a.data, "**/training_labels.csv"), recursive=True)[0])
    generic = dict(zip(tr.MEDICINE_NAME, tr.GENERIC_NAME))
    res = json.load(open(os.path.join(a.ckpt, "hw_cls_dhp_full/results/hw_cls_dhp.json")))
    torch.save({"state_dict": ck["state_dict"]}, os.path.join(dst, "model.pt"))
    json.dump({"arch": ck["arch"], "input": ck["input"], "classes": ck["classes"],
               "generic": {c: generic.get(c) for c in ck["classes"]},
               "dataset": res["dataset"], "test_top1_mean": res["test_top1_mean"], "test_top1_std": res["test_top1_std"]},
              open(os.path.join(dst, "meta.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    # TrOCR + lexicon
    dst = os.path.join(a.out, "trocr_rxhand")
    shutil.copytree(os.path.join(a.ckpt, "hw_trocr_small_full/trocr_rxhand"), dst, dirs_exist_ok=True)
    rx = pd.read_csv(glob.glob(os.path.join(a.data, "**/Train_Label.csv"), recursive=True)[0]).dropna()
    lex = sorted(set(rx.Text.astype(str).str.strip()) | set(tr.MEDICINE_NAME) | set(tr.GENERIC_NAME.dropna()))
    json.dump(lex, open(os.path.join(dst, "lexicon.json"), "w", encoding="utf-8"), ensure_ascii=False)

    # NER
    shutil.copytree(os.path.join(a.ckpt, "ner_banglabert_full/ner_banglabert"), os.path.join(a.out, "ner_banglabert"),
                    dirs_exist_ok=True)
    for root, _, files in os.walk(a.out):
        for f in files:
            p = os.path.join(root, f)
            print(f"{os.path.getsize(p) / 1e6:8.1f} MB  {os.path.relpath(p, a.out)}")


if __name__ == "__main__":
    main()
