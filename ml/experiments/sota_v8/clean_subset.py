"""Second comparison on DHP-BD: the frozen readings on the cleaned test images of the public repository
Shams-Sajid-Rahman/bangla-prescription-analyzer (label_fixes_shams.csv: 66 test images dropped, 10 with another label, 714 left).

  python clean_subset.py --readings readings.json --frozen frozen.json --out clean_subset.json

Fixed on 27 December 2026, before the test images were read. The repository reports 99.16% (708 of 714) for its best combination
and 97.90% for one model; it says that the test images were also used to compare its models. Our models learned from the
published labels, were not chosen with these images, and are not trained again. The main result stays the one on all 780 images.
"""
import argparse
import csv
import hashlib
import json

import fuse
from final_stats import share

ap = argparse.ArgumentParser()
for o in ("--readings", "--frozen", "--out"):
    ap.add_argument(o, required=True)
ap.add_argument("--fixes", default="label_fixes_shams.csv")
a = ap.parse_args()
R = json.load(open(a.readings, encoding="utf-8"))
assert R["frozen_sha256"] == hashlib.sha256(open(a.frozen, "rb").read()).hexdigest()
fix = {r["image"]: r["correct_label"] for r in csv.DictReader(open(a.fixes, encoding="utf-8-sig")) if r["split"] == "test"}
df, _, names = fuse.labels()
gold = {"test/" + r.image: r.text for r in df[(df.set == "dhp") & (df.split == "test")].itertuples()}
new = {k: fuse.C.norm(fix.get(k.split("/")[1], t)) for k, t in gold.items() if fix.get(k.split("/")[1]) != "DROP"}
assert len(gold) == 780 and len(new) == 714 and set(new.values()) <= set(names) and sum(new[k] != gold[k] for k in new) == 10
score = lambda q: share([q[k] == t for k, t in new.items()])  # noqa: E731
out = {"images": len(new), "combined": score({k: v[0] for k, v in R["dhp"].items()}), "single": {t: score(q) for t, q in R["dhp_single"].items()},
       "dropped_images_published_labels": share([R["dhp"][k][0] == t for k, t in gold.items() if k not in new]),
       "relabeled": [[k, gold[k], new[k], R["dhp"][k][0]] for k in new if new[k] != gold[k]],
       "errors": [[k, t, R["dhp"][k][0]] for k, t in new.items() if R["dhp"][k][0] != t], "reported_by_the_repository": {"best": [708, 714], "one_model": 0.9790}}
json.dump(out, open(a.out, "w", encoding="utf-8"), indent=1)
print(json.dumps({k: out[k] for k in ("combined", "single", "dropped_images_published_labels")}, indent=1), len(out["errors"]), "errors")
