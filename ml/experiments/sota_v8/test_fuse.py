"""Test of fuse.py with invented readings: python test_fuse.py <empty folder>. Two readers with independent errors must beat each one; a useless third one must get almost no weight; labels of test files must not matter."""
import json, os, random, subprocess, sys
import common as C, fuse
d = sys.argv[1]; os.makedirs(d, exist_ok=True); rnd = random.Random(0)
df, brand, names = fuse.labels(); rx = df[(df.set == "rx") & (df.split == "train")]; words = sorted(set(rx.text))
def write(tag, job, q, wrong_gold=False):
    with open(f"{d}/{tag}_{job}.jsonl", "w", encoding="utf-8") as f:
        for r in q.itertuples():
            one = random.Random(r.path); c = one.sample(words, 12) + ([r.text] if one.random() < .95 else []); s = {w: rnd.gauss(-6, 2) for w in c}
            if tag != "bad" and r.text in s: s[r.text] = rnd.gauss(-2.2, 2)
            f.write(json.dumps({"set": "rx", "split": r.split, "image": r.image, "gold": "?" if wrong_gold else r.text, "hyps": [], "ll": {w: [v] * 3 for w, v in s.items()}}) + "\n")
for t in ("aa", "bb", "bad"):
    for k in range(5): write(t, f"fold{k}", rx[rx.fold == k].iloc[:150])
    write(t, "full", df[(df.set == "rx") & (df.split == "test")], True)
