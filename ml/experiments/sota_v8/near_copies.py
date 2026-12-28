"""Check made after the test (27 December 2026): does the accuracy on DHP-BD come from near-copies in the training data?

For every test image: the highest correlation (feature of duplicates.py) with an image that the final models were trained on.
  python near_copies.py <data dir> <readings.json> <out.json>
"""
import json
import sys

import numpy as np

from duplicates import feature, load

df = load(sys.argv[1])
df = df[df.set == "dhp"].reset_index(drop=True)
key = (df.split + "/" + df.image).values
gone = set(json.load(open("copies.json"))["of_test"])
F = np.stack([feature(p) for p in df.path])
te, tr = np.where(df.split == "test")[0], np.array([i for i in np.where(df.split != "test")[0] if key[i] not in gone])
assert (len(te), len(tr)) == (780, 3841)
S = F[te] @ F[tr].T
top, near = S.max(1), S.argmax(1)
R = json.load(open(sys.argv[2], encoding="utf-8"))
ok = np.array([R["dhp"][key[i]][0] == df.text[i].lower().strip() for i in te])
same = np.array([df.text[tr[j]].lower() == df.text[i].lower() for i, j in zip(te, near)])
out = {"highest_correlation": {"max": float(top.max()), "median": float(np.median(top))}, "nearest_image_has_the_same_name": float(same.mean()), "by_quarter": [], "above": {}}
for q in np.array_split(np.argsort(top), 4):
    out["by_quarter"].append({"correlation": [float(top[q].min()), float(top[q].max())], "n": len(q), "right": int(ok[q].sum()), "nearest_name_right": float(same[q].mean())})
for t in (0.85, 0.8, 0.7):
    m = top > t
    out["above"][str(t)] = {"n": int(m.sum()), "right_below": int(ok[~m].sum()), "n_below": int((~m).sum())}
json.dump(out, open(sys.argv[3], "w"), indent=1)
print(json.dumps(out, indent=1))
