"""Comparisons with two public projects on the same images, added AFTER the final test (27 December 2026). They choose nothing.

1. rogerwardrin/MediLens (DHP-BD) reports 98.1% and 98.3% on the 780 test images after replacing the labels of 11 of them
   (others/label_fixes_medilens.csv, from its notebook 02_evaluation.ipynb). Our frozen readings are scored with the same labels.
2. theniyazkhan/rxsafe (RxHandBD) publishes what Gemini 3.5 Flash-Lite read, without training, on a random sample of 600 words whose label is a
   medicine name (others/gemini_rxsafe.csv). Test images: our frozen readings. Training images: our readings from the five blocks,
   each by models that had not learned from the image. For 30 of these words it also gives the readings of a Claude model.

  python other_results.py --folder <results/sota_v8> --out other_results.json
"""
import argparse
import csv
import json
import os

import numpy as np

import fuse
from final_stats import cer, compare, share

ap = argparse.ArgumentParser()
ap.add_argument("--folder", required=True)
ap.add_argument("--out", required=True)
a = ap.parse_args()
df, brand, names = fuse.labels()
gold = {(r.set, r.split, os.path.basename(r.image)): r.text for r in df.itertuples()}
load = lambda n: json.load(open(f"{a.folder}/{n}", encoding="utf-8"))  # noqa: E731

D = load("readings_dhp.json")
new = {k[2]: t for k, t in gold.items() if k[:2] == ("dhp", "test")}
assert len(new) == 780
for r in csv.DictReader(open("others/label_fixes_medilens.csv", encoding="utf-8")):
    assert new[r["image"]] == fuse.C.norm(r["published_label"]), r
    new[r["image"]] = fuse.C.norm(r["corrected_label"])
assert set(new.values()) <= set(names)
score = lambda q: share([q["test/" + k] == t for k, t in new.items()])  # noqa: E731
out = {"dhp_labels_of_medilens": {"combined": score({k: v[0] for k, v in D["dhp"].items()}), "single": {t: score(q) for t, q in D["dhp_single"].items()},
                                  "reported": {"augmented": 0.981, "later_model": 0.983},
                                  "changed": [[r, new[r], D["dhp"]["test/" + r][0]] for r in new if new[r] != gold["dhp", "test", r]]}}

Z, X = load("frozen_rx.json"), load("readings_rx.json")
ours = {("test", os.path.basename(k)): v[0] for k, v in X["rx"].items()}
T = sum(fuse.folds_of(f"{a.folder}/sel", Z["rx"], df, brand), [])
ours |= {("train", os.path.basename(k)): p for k, p, _ in fuse.pick(T, np.array(Z["rx_weights"]))}
where = {k[2]: k[1] for k in gold if k[0] == "rx"}
G = [(os.path.basename(r["crop_path"]), r["gold"], r["vlm_text"]) for r in csv.DictReader(open("others/gemini_rxsafe.csv", encoding="utf-8-sig"))]
missing = [g for g in G if g[0] not in where]
other_label = [(k, g, gold["rx", where[k], k]) for k, g, _ in G if k in where and fuse.C.norm(g) != gold["rx", where[k], k]]
use = [(k, gold["rx", where[k], k], fuse.C.norm(v)) for k, g, v in G if k in where and fuse.C.norm(g) == gold["rx", where[k], k]]
out["rx_gemini"] = {"rows": len(G), "not_in_the_ml_release": len(missing), "label_differs": other_label, "as_published": share([fuse.C.norm(g) == fuse.C.norm(v) for _, g, v in G])}
for part in ("test", "train", "all"):
    U = [u for u in use if part == "all" or where[u[0]] == part]
    o, g = np.array([ours[where[k], k] == t for k, t, _ in U]), np.array([v == t for _, t, v in U])
    out["rx_gemini"][part] = {"ours": share(o), "gemini": share(g), "ours_against_gemini": compare(o, g), "cer_ours": cer([ours[where[k], k] for k, _, _ in U], [t for _, t, _ in U]),
                              "cer_gemini": cer([v for _, _, v in U], [t for _, t, _ in U]), "either": share(o | g)}
C30 = [(os.path.basename(r["crop_file"]), fuse.C.norm(r["gold"]), fuse.C.norm(r["claude_reading"]), fuse.C.norm(r["gemini_reading"])) for r in csv.DictReader(open("others/claude30_rxsafe.csv", encoding="utf-8-sig"))]
assert all(gold["rx", where[k], k] == g for k, g, _, _ in C30)
out["rx_claude30"] = {p: {"n": len(U), "claude": sum(c == g for _, g, c, _ in U), "gemini": sum(m == g for _, g, _, m in U), "ours": sum(ours[where[k], k] == g for k, g, _, _ in U)}
                      for p in ("test", "train") for U in [[u for u in C30 if where[u[0]] == p]]}
json.dump(out, open(a.out, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
print(json.dumps(out, indent=1, ensure_ascii=False))
