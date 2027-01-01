"""Evaluation of the runs on the graphics processor, as planned in README.md (written before any of them had a result).
python gpu_eval.py <folder of the runs> <medicine.csv> <out.json>"""
import json, sys
import numpy as np
from scipy.stats import binomtest
import vsca as V
if __name__ == "__main__":
    d, brand_gen = sys.argv[1], V.C.medicines(sys.argv[2]); lists = set(brand_gen[0]) | set(brand_gen[1]); out = {}
    # A. the acceptance rule, unchanged, with readings of newly trained readers
    V.SETS = {"trocrB": ["trocrB"]}
    _, A, _ = V._load((d, "trocrB", lists)); out["A"] = [V.block_job((A, k, K, "trocrB")) for K in (2, 1) for k in range(5)]
    for K in ("forms", "exact"):
        for rule in ("confidence", "score", "VSCA", "VSCA, safe"):
            v = [x["rules"][rule]["0.9"] for x in out["A"] if x["labels"] == K]
            print("A", K, f"{rule:12s} accepts {100*sum(b for _, b in v)/4463:.1f} right {100*sum(a for a, _ in v)/sum(b for _, b in v):.1f} by block", [round(100 * a / b, 1) if b >= 10 else None for a, b in v])
    # B. three more epochs with and without accepted words of the unlabeled block; exact labels; best spelling over three views as in version 8
    ok = {}
    for arm in ("trocrB", "ctl", "vsc", "raw"):
        T = [r for k in range(5) for r in V.F.rx_table(d, [arm], f"fold{k}", {}, lists)]
        ok[arm] = {key: c[int(X[:, 0].argmax())] == g for key, g, c, X in T}; assert len(ok[arm]) == 4463
    keys = sorted(ok["ctl"]); O = {a: np.array([v[k] for k in keys]) for a, v in ok.items()}
    out["B"] = {"right": {a: int(v.sum()) for a, v in O.items()}}
    for a, b in (("vsc", "ctl"), ("raw", "ctl"), ("vsc", "raw"), ("ctl", "trocrB")):
        up, down = int((O[a] & ~O[b]).sum()), int((~O[a] & O[b]).sum())
        out["B"][f"{a} against {b}"] = dict(gain=float(O[a].mean() - O[b].mean()), repaired=up, damaged=down, p=float(binomtest(up, up + down).pvalue) if up + down else 1.0)
    z = out["B"]["vsc against ctl"]; out["B"]["adapt the final reader"] = bool(z["gain"] >= 0.0065 and z["p"] < 0.05)
    json.dump(out, open(sys.argv[3], "w"), indent=1); print(json.dumps(out["B"], indent=1))
