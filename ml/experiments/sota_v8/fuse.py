"""Combine the readings of several models (paper version 8).

  python fuse.py select <folder> --rx trocrL,q3vl4b,... --dhp cnxS-syn,...   selection data only: cross-fitted accuracy, forward selection, ablations
  python fuse.py freeze <folder> --rx ... --dhp ... --out frozen.json        fits the weights on all selection data and stores them with file hashes
  python fuse.py read   <folder> --frozen frozen.json --out readings.json    reads the test images; the labels in the files are ignored
  python fuse.py score  --readings readings.json --frozen frozen.json        compares with the test labels, once

rx (open vocabulary): conditional logit over the union of all candidate spellings of an image. Features: the log-probability of each model,
normalized over its candidates and averaged over three views, and what is known from the training labels and the medicine list.
dhp (78 names): weighted sum of log-probabilities, weights drawn to equality because there are only 780 validation images.
Weights of models are never negative. For fold k the label statistics come from the other four folds, as in the training of the readers.
Files: <tag>_<job>[_s<seed>].jsonl; several seeds of one tag are averaged.
"""
import argparse
import glob
import hashlib
import json
import math
import os
import re
from collections import Counter, defaultdict

import numpy as np
from scipy.optimize import minimize

import common as C

FLOOR = 3.0  # a candidate that a model did not score gets the model's lowest score minus this, and a flag
EXTRA = ["missing", "in_labels", "log_count", "in_medicines", "length"]


def lse(x):
    m = x.max()
    return m + np.log(np.exp(x - m).sum())


def files(d, tag, job):
    f = sorted(p for p in glob.glob(f"{d}/**/{tag}_{job}*.jsonl", recursive=True) if re.fullmatch(re.escape(f"{tag}_{job}") + r"(_s\d+)?", os.path.basename(p)[:-6]))
    assert f, f"no file for {tag} {job}"
    assert len({os.path.basename(p) for p in f}) == len(f), f"same name twice: {f}"
    return f


def read(paths, which):
    """image -> list of records, one per file"""
    out = defaultdict(list)
    for p in paths:
        for line in open(p, encoding="utf-8"):
            r = json.loads(line)
            if r["set"] == which:
                out[r["split"] + "/" + r["image"]].append(r)
    assert all(len(v) == len(paths) for v in out.values()), paths
    return dict(out)


# ---------- rx ----------
def rx_table(d, tags, job, counts, brand):
    """[(image, gold, candidates, features)]; the gold text is only carried along"""
    M = {t: read(files(d, t, job), "rx") for t in tags}
    keys = sorted(M[tags[0]])
    assert all(sorted(M[t]) == keys for t in tags), "the models read different images"
    rows = []
    for k in keys:
        cand = sorted({c for t in tags for r in M[t][k] for c in r["ll"] if c})
        X = np.zeros((len(cand), len(tags) + len(EXTRA)))
        miss = np.zeros(len(cand))
        for j, t in enumerate(tags):
            for r in M[t][k]:
                s = {c: float(np.mean(v)) for c, v in r["ll"].items()}
                lo = min(s.values()) - FLOOR
                x = np.array([s.get(c, lo) for c in cand])
                X[:, j] += np.maximum(x - lse(x), -40) / len(M[t][k])
                miss += np.array([c not in s for c in cand]) / len(M[t][k]) / len(tags)
        X[:, len(tags)] = -miss
        X[:, len(tags) + 1] = [c in counts for c in cand]
        X[:, len(tags) + 2] = [math.log(max(1, counts.get(c, 0))) for c in cand]
        X[:, len(tags) + 3] = [c in brand for c in cand]
        X[:, len(tags) + 4] = [len(c) / 10 for c in cand]
        rows.append((k, M[tags[0]][k][0]["gold"], cand, X))
    return rows


def fit(tables, n_models, l2=2.0, center=0.0):
    """Conditional logit. Images whose truth is not among the candidates teach nothing and are left out."""
    data = [(X, c.index(g)) for _, g, c, X in tables if g in c]
    n = data[0][0].shape[1]
    big, start = np.concatenate([X for X, _ in data]), np.cumsum([0] + [len(X) for X, _ in data])
    gold = start[:-1] + np.array([g for _, g in data])
    owner = np.repeat(np.arange(len(data)), np.diff(start))
    c0 = np.r_[np.full(n_models, center), np.zeros(n - n_models)]

    def f(w):
        s = big @ w
        m = np.maximum.reduceat(s, start[:-1])
        e = np.exp(s - m[owner])
        z = np.add.reduceat(e, start[:-1])
        p = e / z[owner]
        g = big.T @ p - big[gold].sum(0)
        return (np.log(z) + m - s[gold]).sum() + l2 * ((w - c0) ** 2).sum(), g + 2 * l2 * (w - c0)

    r = minimize(f, np.r_[np.full(n_models, 1 / n_models), np.zeros(n - n_models)], jac=True, method="L-BFGS-B", bounds=([(0, None)] * (n_models + 1) + [(None, None)] * n)[:n])
    assert r.success or "ABNORMAL" not in str(r.message), r.message
    return r.x


def pick(tables, w):
    out = []
    for k, _, c, X in tables:
        s = X @ w
        i = int(s.argmax())
        out.append((k, c[i], float(np.exp(s[i] - lse(s)))))
    return out


def right(tables, w):
    return np.array([p == g for (_, p, _), (_, g, _, _) in zip(pick(tables, w), tables)])


def cross(folds, n_models, cols=None):
    """Every fold is read with weights from the other folds."""
    cut = (lambda T: [(k, g, c, X[:, cols]) for k, g, c, X in T]) if cols is not None else (lambda T: T)
    F = [cut(T) for T in folds]
    return np.concatenate([right(F[i], fit(sum(F[:i] + F[i + 1:], []), n_models)) for i in range(len(F))])


# ---------- dhp ----------
def dhp_table(d, tags, job, names):
    keys, S, gold = None, [], None
    for t in tags:
        M = read(files(d, t, job), "dhp")
        keys = keys or sorted(M)
        assert sorted(M) == keys, t
        L = []
        for k in keys:
            z = []
            for r in M[k]:
                if "p" in r:
                    z.append(np.log(np.mean(r["p"], 0) + 1e-7))
                else:
                    x = np.array([np.mean(r["ll"][n]) for n in names])
                    z.append(np.maximum(x - lse(x), -16))
            L.append(np.mean(z, 0))
        S.append(L)
        gold = [M[k][0]["gold"] for k in keys]
    X = np.array(S).transpose(1, 2, 0)  # image, name, model
    return [(k, g, names, x) for k, g, x in zip(keys, gold, X)]


def fit_dhp(T, l2=20.0):
    m = T[0][3].shape[1]
    return fit(T, m, l2=l2, center=1 / m) if m > 1 else np.ones(1)


def cross_dhp(T, parts=5):
    idx = np.random.default_rng(0).permutation(len(T)) % parts
    ok = np.zeros(len(T), bool)
    for i in range(parts):
        w = fit_dhp([t for t, j in zip(T, idx) if j != i])
        q = np.where(idx == i)[0]
        ok[q] = right([T[j] for j in q], w)
    return ok


# ---------- data ----------
def labels(env=os.environ):
    df = C.load(env["RX_DIR"], env["DHP_DIR"], env.get("COPIES", "copies.json"))
    brand, gen = C.medicines(env["MED_CSV"])
    return df, set(brand) | set(gen), sorted(set(df[(df.set == "dhp") & (df.split == "train")].text))


def show(name, ok):
    k, n = int(ok.sum()), len(ok)
    print(f"{name:42s} {100 * k / n:6.2f}%  +-{100 * math.sqrt(k / n * (1 - k / n) / n):.2f}  ({k}/{n})", flush=True)


def folds_of(d, tags, df, brand, use=range(C.FOLDS)):
    rx = df[(df.set == "rx") & (df.split == "train")]
    return [rx_table(d, tags, f"fold{k}", Counter(rx[rx.fold != k].text), brand) for k in use]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["select", "freeze", "read", "score"])
    ap.add_argument("folder", nargs="?")
    for o in ("--rx", "--dhp", "--frozen", "--readings", "--out"):
        ap.add_argument(o, default="")
    ap.add_argument("--folds", default="")  # a first look while some folds are still missing, e.g. 0,1,2,3
    ap.add_argument("--equal", action="store_true")  # freeze: rx models with equal weights and without word lists
    a = ap.parse_args()
    assert not a.folds or a.mode == "select", "weights are fitted on all folds"
    use = [int(k) for k in a.folds.split(",")] if a.folds else range(C.FOLDS)
    rx, dhp = ([t for t in x.split(",") if t] for x in (a.rx, a.dhp))
    df, brand, names = labels()
    if a.mode == "select":
        if rx:
            F, n = folds_of(a.folder, rx, df, brand, use), len(rx)
            allc = sum(F, [])
            show("rx: truth among the candidates", np.array([g in c for _, g, c, _ in allc]))
            ex = list(range(n, n + len(EXTRA)))
            for j, t in enumerate(rx):
                show(f"rx: {t} alone, readings only", np.array([c[int(X[:, j].argmax())] == g for _, g, c, X in allc]))
                show(f"rx: {t} with word knowledge", cross(F, 1, [j] + ex))
            show("rx: all, equal weights, no knowledge", np.array([c[int(X[:, :n].sum(1).argmax())] == g for _, g, c, X in allc]))
            show("rx: all, fitted, no knowledge", cross(F, n, list(range(n + 1))))
            full = cross(F, n)
            show("rx: all, fitted, with knowledge", full)
            for j, t in enumerate(rx if n > 1 else []):
                show(f"rx: without {t}", cross(F, n - 1, [q for q in range(n + len(EXTRA)) if q != j]))
            print("weights", dict(zip(rx + EXTRA, fit(allc, n).round(3).tolist())))
            known = [Counter(df[(df.set == "rx") & (df.split == "train") & (df.fold != k)].text) for k in use]
            seen = np.array([g in known[k] for k, T in enumerate(F) for _, g, _, _ in T])
            show("rx: words that occur in the training labels", full[seen]), show("rx: new words", full[~seen])
        if dhp:
            T = dhp_table(a.folder, dhp, "fold0", names)
            for j, t in enumerate(dhp):
                show(f"dhp: {t}", np.array([names[int(X[:, j].argmax())] == g for _, g, _, X in T]))
            show("dhp: equal weights", np.array([names[int(X.sum(1).argmax())] == g for _, g, _, X in T]))
            show("dhp: fitted", cross_dhp(T))
            print("weights", dict(zip(dhp, fit_dhp(T).round(3).tolist())))
    elif a.mode == "freeze":
        assert a.out and not os.path.exists(a.out), "a frozen configuration is never overwritten"
        h = lambda t, jobs: {os.path.basename(p): hashlib.sha256(open(p, "rb").read()).hexdigest() for j in jobs for p in files(a.folder, t, j)}  # noqa: E731
        z = {"code_sha256": hashlib.sha256(open(__file__, "rb").read()).hexdigest(), "rx": rx, "dhp": dhp, "names": names}
        if rx:
            z["rx_weights"] = [1 / len(rx)] * len(rx) + [0.0] * len(EXTRA) if a.equal else fit(sum(folds_of(a.folder, rx, df, brand), []), len(rx)).tolist()
            z["rx_files"] = {t: h(t, [f"fold{k}" for k in range(C.FOLDS)]) for t in rx}
        if dhp:
            z["dhp_weights"] = fit_dhp(dhp_table(a.folder, dhp, "fold0", names)).tolist()
            z["dhp_files"] = {t: h(t, ["fold0"]) for t in dhp}
        json.dump(z, open(a.out, "w", encoding="utf-8"), indent=1)
        print("frozen:", hashlib.sha256(open(a.out, "rb").read()).hexdigest())
    elif a.mode == "read":
        z = json.load(open(a.frozen, encoding="utf-8"))
        assert not os.path.exists(a.out), "the test images were already read"
        assert z["code_sha256"] == hashlib.sha256(open(__file__, "rb").read()).hexdigest(), "fuse.py was changed after freezing"
        out = {"frozen_sha256": hashlib.sha256(open(a.frozen, "rb").read()).hexdigest()}
        if z["rx"]:
            T = rx_table(a.folder, z["rx"], "full", Counter(df[(df.set == "rx") & (df.split == "train")].text), brand)
            out["rx"] = {k: [p, round(s, 4)] for k, p, s in pick(T, np.array(z["rx_weights"]))}
            out["rx_single"] = {t: {k: c[int(X[:, j].argmax())] for k, _, c, X in T} for j, t in enumerate(z["rx"])}
        if z["dhp"]:
            T = dhp_table(a.folder, z["dhp"], "full", names)
            out["dhp"] = {k: [p, round(s, 4)] for k, p, s in pick(T, np.array(z["dhp_weights"]))}
            out["dhp_single"] = {t: {k: names[int(X[:, j].argmax())] for k, _, _, X in T} for j, t in enumerate(z["dhp"])}
        json.dump(out, open(a.out, "w", encoding="utf-8"), indent=0, ensure_ascii=False)
        print({k: len(v) for k, v in out.items() if isinstance(v, dict)})
    else:
        R = json.load(open(a.readings, encoding="utf-8"))
        assert R["frozen_sha256"] == hashlib.sha256(open(a.frozen, "rb").read()).hexdigest()
        test = df[df.split == "test"]
        gold = {(r.set, "test/" + r.image): r.text for r in test.itertuples()}
        for s in ("rx", "dhp"):
            if s in R:
                assert len(R[s]) == sum(k[0] == s for k in gold), "not all test images were read"
                show(f"{s} test, combined", np.array([p == gold[s, k] for k, (p, _) in R[s].items()]))
                for t, q in R[s + "_single"].items():
                    show(f"{s} test, {t}", np.array([p == gold[s, k] for k, p in q.items()]))


if __name__ == "__main__":
    main()
