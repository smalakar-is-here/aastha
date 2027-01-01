"""Vocabulary-shift-corrected acceptance (VSCA) of handwritten words (paper version 9).

A reader is right far more often for words that occur in its training labels than for new ones, and the share of new words changes from batch to
batch. A cut-off that was set on one mix is therefore wrong on another. VSCA
  1. scores each reading with a logistic model of "the reading is right" (evidence of the readers, split into known and new spellings),
  2. estimates the share of new words of the unlabeled batch with EM (Saerens et al. 2002) for the hidden class "the true word is new",
  3. sets the cut-off on calibration words that are weighted to this share.
Everything that is learned for a block comes from the other blocks; scores of calibration words are cross-fitted.

  python vsca.py dev  <readings> <medicine.csv> --out dev.json                      training blocks only
  python vsca.py read <readings> <medicine.csv> --full <test readings> --out r.json  accepts test words; labels of the test images are not used
"""
import argparse, hashlib, json, os, re, sys, warnings
from collections import Counter
from multiprocessing import Pool
import numpy as np
from scipy.stats import beta as Beta
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../sota_v8"))
import common as C, fuse as F
warnings.filterwarnings("ignore", category=FutureWarning)

FORM = {"tab": "tablet", "tabs": "tablet", "tablets": "tablet", "cap": "capsule", "caps": "capsule", "inj": "injection", "syp": "syrup", "syr": "syrup",
        "supp": "suppository", "susp": "suspension", "oint": "ointment"}
SETS = {"three": ["trocrL", "trocrB", "q3vl4b"], "trocrL": ["trocrL"], "trocrB": ["trocrB"], "q3vl4b": ["q3vl4b"], "q35-4b": ["q35-4b"], "trocrB-syn2": ["trocrB-syn2"]}
TARGETS = (0.90, 0.95)


def canon(s):
    """Spelling without spaces and hyphens, abbreviated dosage forms written out: 'tab' = 'tablet', 'max pro' = 'maxpro'."""
    return "".join(FORM.get(w, w) for w in re.sub(r"[^a-z0-9]+", " ", s.lower()).split())


def lse(x):
    m = x.max()
    return m + np.log(np.exp(x - m).sum())


def features(T, n, counts, lists):
    """One row per image. T: (image, label, candidates, log-probabilities of n readers). The label only fills the last three arrays."""
    top = [c[int(X[:, :n].mean(1).argmax())] for _, _, c, X in T]
    batch, out, exact, same, new = Counter(top), [], [], [], []
    for (_, g, c, X), t in zip(T, top):
        s = X[:, :n].mean(1)
        p, i, o = np.exp(s - lse(s)), int(s.argmax()), np.sort(s)[::-1]
        kn, own = np.array([w in counts for w in c]), [int(X[:, j].argmax()) for j in range(n)]
        out.append([s[i], o[0] - o[1] if len(o) > 1 else 20, p[i], p[kn].sum(), np.log(p[kn].max() + 1e-9) if kn.any() else -20, np.log(p[~kn].max() + 1e-9) if (~kn).any() else -20,
                    *X[i, :n], X[:, :n].max(0).mean(), sum(q == i for q in own), len(set(own)), kn[i], np.log1p(counts.get(t, 0)), t in lists, len(t), -(p * np.log(p + 1e-12)).sum(), np.log(batch[t])])
        exact.append(t == g), same.append(canon(t) == canon(g)), new.append(g not in counts)
    return np.array(out, float), np.array(exact), np.array(same), np.array(new), [k for k, *_ in T], top


def model():
    return make_pipeline(StandardScaler(), LogisticRegression(C=0.3, max_iter=3000))


def prob(X, y, Z):
    return model().fit(X, y).predict_proba(Z)[:, 1]


def share(pn, ps):
    """Share of new words in a batch, from the probabilities pn of a model that was trained with the share ps."""
    q = ps
    for _ in range(1000):
        a, b = pn * q / ps, (1 - pn) * (1 - q) / (1 - ps)
        q = float(np.clip(np.mean(a / (a + b)), .01, .99))
    return q


def cut(score, ok, w, target):
    o = np.argsort(-score, kind="stable")
    h = np.where(np.cumsum((ok * w)[o]) / np.cumsum(w[o]) >= target)[0]
    return float(score[o][h[-1]]) if len(h) else np.inf


def cut_sgr(score, ok, target, delta=0.05):
    """Geifman and El-Yaniv 2017: the largest acceptance whose Clopper-Pearson bound of the error stays below 1 - target (binary search, Bonferroni)."""
    s, n = np.sort(score)[::-1], len(score)
    m, lo, hi, best = int(np.ceil(np.log2(n))), 0, n - 1, np.inf
    for _ in range(m):
        q = (lo + hi) // 2
        a = score >= s[q]
        k = int((~ok[a]).sum())
        if (1.0 if k == a.sum() else Beta.ppf(1 - delta / m, k + 1, a.sum() - k)) <= 1 - target:
            best, lo = float(s[q]), q + 1
        else:
            hi = q - 1
        if lo > hi:
            break
    return best


def learn(A, o, K=2):
    """Everything that a batch needs, from the blocks o. K: 1 exact labels, 2 labels with equal dosage forms."""
    cat = lambda i, js: np.concatenate([A[j][i] for j in js])  # noqa: E731
    r = lambda j: [i for i in o if i != j]  # noqa: E731
    S = np.concatenate([prob(cat(0, r(j)), cat(K, r(j)), A[j][0]) for j in o])
    gap = max(0.0, max(A[j][3].mean() - share(prob(cat(0, r(j)), cat(3, r(j)), A[j][0]), cat(3, r(j)).mean()) for j in o))
    return dict(X=cat(0, o), ok=cat(K, o), new=cat(3, o), S=S, gap=gap, sizes=[len(A[j][0]) for j in o], ps=float(cat(3, o).mean()),
                score=model().fit(cat(0, o), cat(K, o)), novel=model().fit(cat(0, o), cat(3, o)))


def rules(M, X, target, true_share=None):
    """name -> (score of the batch, cut-off). Only the oracle sees the labels of the batch."""
    s, one = M["score"].predict_proba(X)[:, 1], np.ones(len(M["S"]))
    pi, ps, Z = share(M["novel"].predict_proba(X)[:, 1], M["ps"]), M["ps"], M["new"]
    w = lambda q: np.where(Z, q / ps, (1 - q) / (1 - ps))  # noqa: E731
    d = model().fit(np.r_[M["X"], X], np.r_[np.zeros(len(M["X"])), np.ones(len(X))]).predict_proba(M["X"])[:, 1]  # covariate shift: density ratio from a domain classifier
    e = np.cumsum([0] + M["sizes"])
    out = {"confidence": (X[:, 2], cut(M["X"][:, 2], M["ok"], one, target)),
           "confidence, SGR bound": (X[:, 2], cut_sgr(M["X"][:, 2], M["ok"], target)),
           "score": (s, cut(M["S"], M["ok"], one, target)),
           "score, SGR bound": (s, cut_sgr(M["S"], M["ok"], target)),
           "score, covariate shift": (s, cut(M["S"], M["ok"], np.clip(d / (1 - d), 0, np.quantile(d / (1 - d), .99)), target)),
           "score, worst block": (s, max(cut(M["S"][a:b], M["ok"][a:b], one[a:b], target) for a, b in zip(e, e[1:]))),
           "confidence, VSCA weights": (X[:, 2], cut(M["X"][:, 2], M["ok"], w(pi), target)),
           "VSCA": (s, cut(M["S"], M["ok"], w(pi), target)),
           "VSCA, safe": (s, cut(M["S"], M["ok"], w(min(.99, pi + M["gap"])), target))}
    if true_share is not None:
        out["true share (oracle)"] = (s, cut(M["S"], M["ok"], w(float(np.clip(true_share, .01, .99))), target))
    return out, pi


def aurc(ok, conf):
    o = np.argsort(-conf, kind="stable")
    return float(np.mean(np.cumsum(~ok[o]) / np.arange(1, len(ok) + 1)))


def block_job(a):
    """One held-out block: cut-offs for the whole block and for blocks whose share of new words was changed by resampling."""
    A, k, K, name = a
    M, (X, _, _, z, _, _), ok = learn(A, [j for j in range(5) if j != k], K), A[k], A[k][K]
    R = {"set": name, "block": k, "labels": {1: "exact", 2: "forms"}[K], "n": len(ok), "new": float(z.mean()), "accuracy": float(ok.mean()), "gap": M["gap"],
         "aurc": {"confidence": aurc(ok, X[:, 2]), "score": aurc(ok, M["score"].predict_proba(X)[:, 1])}}
    R["rules"] = {}
    for t in TARGETS:
        q, pi = rules(M, X, t, z.mean())
        R["share"] = pi
        for n, (s, c) in q.items():
            R["rules"].setdefault(n, {})[str(t)] = [int(ok[s >= c].sum()), int((s >= c).sum())]
    if name == "three" and K == 2:  # changed mixes: 400 words, share of new words set, 20 draws each
        rng, R["mix"] = np.random.default_rng(100 + k), []
        for q in (.05, .2, .35, .5, .65, .8):
            for _ in range(20):
                i = np.r_[rng.choice(np.where(z)[0], round(400 * q)), rng.choice(np.where(~z)[0], 400 - round(400 * q))]
                U, pi = rules(M, X[i], .9, q)
                R["mix"].append([q, pi, {n: [int(ok[i][s >= c].sum()), int((s >= c).sum())] for n, (s, c) in U.items()}])
    return R


def tables(d, tags, lists, job=None):
    return [F.rx_table(d, tags, job or f"fold{k}", Counter(), lists) for k in (range(5) if job is None else [0])]


def _load(a):
    d, name, lists = a
    T = tables(d, SETS[name], lists)
    G = [[g for _, g, _, _ in t] for t in T]
    return name, [features(T[k], len(SETS[name]), Counter(g for j in range(5) if j != k for g in G[j]), lists) for k in range(5)], G


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["dev", "read"]), ap.add_argument("folder"), ap.add_argument("medicines")
    ap.add_argument("--full", default=""), ap.add_argument("--out", required=True), ap.add_argument("--jobs", type=int, default=4)
    a = ap.parse_args()
    brand, gen = C.medicines(a.medicines)
    lists = set(brand) | set(gen)
    if a.mode == "dev":
        with Pool(a.jobs) as p:
            D = p.map(_load, [(a.folder, n, lists) for n in SETS], chunksize=1)
            R = p.map(block_job, [(A, k, K, n) for n, A, _ in D for K in (2, 1) for k in range(5)], chunksize=1)
        json.dump(R, open(a.out, "w"), indent=0)
        for n in SETS:
            for lab in ("forms", "exact"):
                r = [x for x in R if x["set"] == n and x["labels"] == lab]
                print(f"== {n}, {lab}: right {100 * np.average([x['accuracy'] for x in r], weights=[x['n'] for x in r]):.1f}% | share of new words, true/estimated:", " ".join(f"{x['new']:.2f}/{x['share']:.2f}" for x in r),
                      "| AURC conf/score", " ".join(f"{x['aurc']['confidence']:.3f}/{x['aurc']['score']:.3f}" for x in r))
                for rule in r[0]["rules"]:
                    line = f"   {rule:26s}"
                    for t in map(str, TARGETS):
                        v = [x["rules"][rule][t] for x in r]
                        line += f" | {t}: right {100 * sum(q[0] for q in v) / max(1, sum(q[1] for q in v)):5.1f} accepts {100 * sum(q[1] for q in v) / sum(x['n'] for x in r):5.1f}  by block " + " ".join(f"{100 * u / c:4.0f}" if c >= 10 else "   -" for u, c in v)
                    if n == "three" or rule in ("confidence", "VSCA"):
                        print(line)
        m = [z for x in R if "mix" in x for z in x["mix"]]
        print("changed mixes, target 0.90: share -> right% (accepts%)")
        for rule in ("confidence", "score", "score, covariate shift", "VSCA", "VSCA, safe", "true share (oracle)"):
            print(f"   {rule:26s}", " ".join(f"{q}: {100 * sum(z[2][rule][0] for z in m if z[0] == q) / max(1, sum(z[2][rule][1] for z in m if z[0] == q)):.1f} ({100 * np.mean([z[2][rule][1] / 400 for z in m if z[0] == q]):.0f})" for q in sorted({z[0] for z in m})))
    else:
        assert not os.path.exists(a.out), "the test images were already read"
        out = {"code_sha256": hashlib.sha256(open(__file__, "rb").read()).hexdigest(), "sets": {}}
        for name in ("three", "trocrL", "trocrB", "q3vl4b"):
            _, A, G = _load((a.folder, name, lists))
            T = [(k, "", c, X) for k, _, c, X in tables(a.full, SETS[name], lists, "full")[0]]  # labels are removed here
            X, _, _, _, keys, top = features(T, len(SETS[name]), Counter(g for t in G for g in t), lists)
            for K, lab in ((2, "forms"), (1, "exact")):
                M, res = learn(A, list(range(5)), K), {"share": None, "rules": {}}
                for t in TARGETS:
                    q, res["share"] = rules(M, X, t)
                    res["rules"][str(t)] = {n: (s >= c).astype(int).tolist() for n, (s, c) in q.items()}
                res["score"], res["confidence"], res["gap"] = M["score"].predict_proba(X)[:, 1].tolist(), X[:, 2].tolist(), M["gap"]
                out["sets"][f"{name}/{lab}"] = res
            out["sets"][f"{name}/readings"] = dict(zip(keys, top))
        json.dump(out, open(a.out, "w"))
        print("read", len(keys), "images")


if __name__ == "__main__":
    main()
