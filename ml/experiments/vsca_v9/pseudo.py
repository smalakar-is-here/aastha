"""Accepted words of an unlabeled block as training labels.   python pseudo.py <readings> <medicine.csv> <out folder>"""
import json, os, sys
import vsca as V
if __name__ == "__main__":
    brand, gen = V.C.medicines(sys.argv[2]); os.makedirs(sys.argv[3], exist_ok=True)
    _, A, _ = V._load((sys.argv[1], "three", set(brand) | set(gen)))
    for k in range(5):
        M = V.learn(A, [j for j in range(5) if j != k], 2); q, _ = V.rules(M, A[k][0], .9)
        for arm, rule in (("vsc", "VSCA"), ("raw", "score")):
            s, c = q[rule]; z = [[key.split("/")[1], t] for key, t, a in zip(A[k][4], A[k][5], s >= c) if a]
            json.dump(z, open(f"{sys.argv[3]}/{arm}_fold{k}.json", "w")); print(arm, k, len(z))
