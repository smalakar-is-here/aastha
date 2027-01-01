"""Exploration on TRAINING blocks only: acceptance rules for an unlabeled batch with an unknown share of new words.

Latent class z: the true word is new to the readers' training labels. Assumption: p(features | z) is stable, P(z = new) changes per batch.
Everything for block k (correctness model, novelty model, thresholds) comes from the other four blocks, cross-fitted inside them.
"""
import sys, os
from collections import Counter
from multiprocessing import Pool
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../sota_v8"))
import fuse as F, common as C
D = sys.argv[1]; TAGS = ["trocrL", "trocrB", "q3vl4b"]
brand, gen = C.medicines(sys.argv[2]); LISTS = set(brand) | set(gen)
def table(k): return F.rx_table(D, TAGS, f"fold{k}", Counter(), LISTS)
def lse(x): m = x.max(); return m + np.log(np.exp(x - m).sum())
def feats(T, counts):
    """one row per image; no label is used"""
    out, ok, new = [], [], []
    batch = Counter(); tops = []
    for _, g, c, X in T:
        s = X[:, :3].mean(1); tops.append(c[int(s.argmax())]); batch[tops[-1]] += 1
    for (_, g, c, X), t in zip(T, tops):
        s = X[:, :3].mean(1); p = np.exp(s - lse(s)); i = int(s.argmax()); o = np.sort(s)[::-1]
        kn = np.array([w in counts for w in c]); own = [int(X[:, j].argmax()) for j in range(3)]
        out.append([s[i], o[0] - o[1] if len(o) > 1 else 20, p[i], p[kn].sum(), np.log(p[kn].max() + 1e-9) if kn.any() else -20, np.log(p[~kn].max() + 1e-9) if (~kn).any() else -20,
                    *X[i, :3], X[:, :3].max(0).mean(), sum(q == i for q in own), len(set(own)), kn[i], np.log1p(counts.get(t, 0)), t in LISTS, len(t), -(p * np.log(p + 1e-12)).sum(), np.log(batch[t])])
        ok.append(t == g); new.append(g not in counts)
    return np.array(out, float), np.array(ok), np.array(new)
def models():
    return {"lr": lambda: make_pipeline(StandardScaler(), LogisticRegression(C=0.3, max_iter=2000)),
            "gb": lambda: HistGradientBoostingClassifier(max_depth=3, learning_rate=0.05, max_iter=120, min_samples_leaf=40, l2_regularization=5)}
def em(pn, ps, it=500):
    """Saerens et al.: share of new words in the batch from posteriors pn under the source share ps"""
    q = ps
    for _ in range(it):
        a = pn * q / ps; b = (1 - pn) * (1 - q) / (1 - ps); q = np.clip(np.mean(a / (a + b)), .01, .99)
    return q
def cut(score, ok, w, target):
    o = np.argsort(-score); prec = np.cumsum((ok * w)[o]) / np.cumsum(w[o]); h = np.where(prec >= target)[0]
    return score[o][h[-1]] if len(h) else np.inf
def aurc(ok, conf):
    o = np.argsort(-conf); return float(np.mean(np.cumsum(~ok[o]) / np.arange(1, len(ok) + 1)))
if __name__ == "__main__":
    with Pool(4) as p: T = p.map(table, range(5))
    G = [[g for _, g, _, _ in t] for t in T]
    def data(k, away):  # features of block k when words of the blocks 'away' are counted as unknown to the statistics
        return feats(T[k], Counter(g for j in range(5) if j != k for g in G[j]))
    A = [data(k, None) for k in range(5)]
    for mname, mk in models().items():
        res = {}
        for k in range(5):
            o = [j for j in range(5) if j != k]
            cat = lambda i, js: np.concatenate([A[j][i] for j in js])
            # cross-fitted scores inside the four blocks
            sc, nv = {}, {}
            for j in o:
                r = [i for i in o if i != j]
                sc[j] = mk().fit(cat(0, r), cat(1, r)).predict_proba(A[j][0])[:, 1]
                nv[j] = mk().fit(cat(0, r), cat(2, r)).predict_proba(A[j][0])[:, 1]
            S, OK, Z = np.concatenate([sc[j] for j in o]), cat(1, o), cat(2, o)
            m, n = mk().fit(cat(0, o), OK), mk().fit(cat(0, o), Z)
            s, pn = m.predict_proba(A[k][0])[:, 1], n.predict_proba(A[k][0])[:, 1]
            ok, z = A[k][1], A[k][2]; ps = Z.mean(); pi = em(pn, ps)
            def show(name, t, ss=None):
                a = (s if ss is None else ss) >= t; res.setdefault(name, []).append((ok[a].sum(), a.sum(), len(a)))
            for tg in (.9, .95):
                show(f"plain {tg}", cut(S, OK, np.ones(len(S)), tg))
                show(f"EM share {tg}", cut(S, OK, np.where(Z, pi / ps, (1 - pi) / (1 - ps)), tg))
                show(f"true share {tg}", cut(S, OK, np.where(Z, z.mean() / ps, (1 - z.mean()) / (1 - ps)), tg))
                show(f"worst block {tg}", max(cut(sc[j], A[j][1], np.ones(len(sc[j])), tg) for j in o))
            print(mname, k, f"true new {z.mean():.3f} EM {pi:.3f} source {ps:.3f} | AURC {aurc(ok, s):.4f} fused conf {aurc(ok, A[k][0][:, 2]):.4f}")
        for n_, v in res.items(): print(f"  {n_:18s}", " ".join(f"{100*a/max(b,1):5.1f}@{100*b/c:4.1f}" for a, b, c in v), "| mean acc.", round(100 * np.mean([b / c for _, b, c in v]), 1))
