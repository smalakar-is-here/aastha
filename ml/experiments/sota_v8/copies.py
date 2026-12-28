"""copies.json: images of DHP-BD that are copies (correlation above .90 with equal label) of a test or a validation image.

Usage: python copies.py <data dir> <out.json>    (uses the feature of duplicates.py)
"""
import json
import sys

import numpy as np

from duplicates import feature, load

if __name__ == "__main__":
    df = load(sys.argv[1])
    df = df[df.set == "dhp"].reset_index(drop=True)
    F = np.stack([feature(p) for p in df.path])
    S = F @ F.T
    key = (df.split + "/" + df.image).values
    out = {}
    for name, part, others in (("of_test", "test", ("train", "val")), ("of_val", "val", ("train",))):
        a, b = np.where(df.split == part)[0], np.where(df.split.isin(others))[0]
        hit = (S[np.ix_(a, b)] > 0.90)
        out[name] = sorted({key[j] for j in b[hit.any(0)]})
        out[name + "_n"] = {o: sum(k.startswith(o + "/") for k in out[name]) for o in others}
        out[part + "_with_copy"] = sorted(key[i].split("/")[1] for i in a[hit.any(1)])
        diff = sum(df.text[a[i]].lower() != df.text[b[j]].lower() for i, j in zip(*np.where(hit)))
        out[name + "_pairs_with_other_label"] = int(diff)
    t = np.where(df.split == "test")[0]
    H = (S[np.ix_(t, t)] > 0.90) & ~np.eye(len(t), dtype=bool)
    out["test_with_copy_in_test"] = sorted(key[i].split("/")[1] for i in t[H.any(1)])
    json.dump(out, open(sys.argv[2], "w"), indent=0)
    print({k: (len(v) if isinstance(v, list) else v) for k, v in out.items()})
