"""Copies of test images among the training images of both handwriting datasets.

Every image is squashed to 128 x 128 gray values (the form in which RxHandBD is published), reduced to 32 x 32, normalized,
and compared by correlation. Writes duplicates.json: training images that have to leave the training data.
Usage: python duplicates.py <data dir> <out.json>
"""
import glob
import json
import os
import sys

import numpy as np
import pandas as pd
from PIL import Image


def load(root):
    rows = []
    rx = f"{root}/rxhandbd/extracted"
    for split, d, c in (("train", "Train_Set", "Train_Label.csv"), ("test", "Test_Set", "Test_Labels.csv")):
        for a, b in pd.read_csv(f"{rx}/{c}").dropna().itertuples(index=False):
            rows.append(("rx", split, a, str(b).strip(), f"{rx}/{d}/{a}"))
    for d, p, split in (("Training", "training", "train"), ("Validation", "validation", "val"), ("Testing", "testing", "test")):
        c = glob.glob(f"{root}/doctors_handwritten_prescription_bd/**/{p}_labels.csv", recursive=True)[0]
        for r in pd.read_csv(c).itertuples(index=False):
            rows.append(("dhp", split, str(r.IMAGE), r.MEDICINE_NAME, os.path.join(os.path.dirname(c), f"{p}_words", str(r.IMAGE))))
    return pd.DataFrame(rows, columns=["set", "split", "image", "text", "path"])


def feature(p):
    im = Image.open(p).convert("L").resize((128, 128), Image.BILINEAR)
    a = np.asarray(im, np.float32)
    lo, hi = np.percentile(a, 2), np.percentile(a, 98)
    a = np.clip((a - lo) / max(1.0, hi - lo), 0, 1)
    b = np.asarray(Image.fromarray((a * 255).astype(np.uint8)).resize((32, 32), Image.BOX), np.float32).ravel()
    b -= b.mean()
    return b / (np.linalg.norm(b) + 1e-6)


if __name__ == "__main__":
    df = load(sys.argv[1])
    F = np.stack([feature(p) for p in df.path])
    test = df.split.eq("test").values
    out = {"n": df.groupby(["set", "split"]).size().rename(lambda x: x).to_dict().__repr__(), "pairs": []}
    S = F[test] @ F.T
    ti = np.where(test)[0]
    for thr in (0.999, 0.99, 0.98, 0.97, 0.96, 0.95, 0.93, 0.9):
        h = S > thr
        c = {}
        for i, j in zip(*np.where(h)):
            if ti[i] == j:
                continue
            a, b = df.iloc[ti[i]], df.iloc[j]
            k = f"{a['set']}-test ~ {b['set']}-{b['split']}"
            c.setdefault(k, set()).add(ti[i])
        print(thr, {k: len(v) for k, v in sorted(c.items())}, flush=True)
    for i, j in zip(*np.where(S > 0.90)):
        if ti[i] != j:
            a, b = df.iloc[ti[i]], df.iloc[j]
            out["pairs"].append([a["set"], a.image, a.text, b["set"], b.split, b.image, b.text, round(float(S[i, j]), 4)])
    out["pairs"].sort(key=lambda r: -r[-1])
    json.dump(out, open(sys.argv[2], "w"), indent=0, ensure_ascii=False)
    same = [r for r in out["pairs"] if r[2].lower() == r[6].lower()]
    print("pairs > .90:", len(out["pairs"]), "with equal text:", len(same))
    for lo, hi in ((0.98, 1.01), (0.97, 0.98), (0.96, 0.97), (0.95, 0.96), (0.93, 0.95), (0.9, 0.93)):
        q = [r for r in out["pairs"] if lo <= r[-1] < hi]
        print(lo, len(q), "equal text", np.mean([r[2].lower() == r[6].lower() for r in q]) if q else None, q[:4])
