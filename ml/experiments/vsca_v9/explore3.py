"""Exploration on TRAINING blocks only: acceptance per batch, strict labels and labels with equal form words."""
import sys, os, re, warnings
warnings.filterwarnings("ignore")
from collections import Counter
from multiprocessing import Pool
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import explore2 as E
FORM = {"tab": "tablet", "tabs": "tablet", "tablets": "tablet", "cap": "capsule", "caps": "capsule", "inj": "injection", "syp": "syrup", "syr": "syrup", "supp": "suppository", "susp": "suspension", "oint": "ointment"}
def canon(s): return "".join(FORM.get(w, w) for w in re.sub(r"[^a-z0-9]+", " ", s.lower()).split())
def lenient(T):
    out = []
    for _, g, c, X in T:
        out.append(canon(c[int(X[:, :3].mean(1).argmax())]) == canon(g))
    return np.array(out)
def logit(p): p = np.clip(p, 1e-3, 1 - 1e-3); return np.log(p / (1 - p))
def ctx(X, pn, ps, B):
    """batch-conditioned features: estimated share of new words and mean agreement of the batch; every batch is a run of consecutive images"""
    n = len(X); q = np.array_split(np.arange(n), B); out = np.zeros((n, 2)); pi = []
    for i in q:
        p = E.em(pn[i], ps); pi.append(p); out[i] = logit(p), X[i, 10].mean()
    return np.c_[X, out], q, pi
def evaluate(args):
    mname, B, kind = args; mk = E.models()[mname]; res = {}; share = []
    for k in range(5):
        o = [j for j in range(5) if j != k]; cat = lambda i, js: np.concatenate([A[j][i] for j in js]); K = {"strict": 1, "forms": 3}[kind]
        nv = {j: mk().fit(cat(0, [i for i in o if i != j]), cat(2, [i for i in o if i != j])).predict_proba(A[j][0])[:, 1] for j in o}
        nk = mk().fit(cat(0, o), cat(2, o)).predict_proba(A[k][0])[:, 1]; ps = cat(2, o).mean()
        Q = {j: ctx(A[j][0], nv[j], np.mean(cat(2, [i for i in o if i != j])), B) for j in o}; Qk = ctx(A[k][0], nk, ps, B)
        ok, z, OK, Z = A[k][K], A[k][2], cat(K, o), cat(2, o)
        pr = {}
        for name, g in (("plain", lambda j: A[j][0]), ("batch", lambda j: Q[j][0])):
            S = np.concatenate([mk().fit(np.concatenate([g(i) for i in o if i != j]), cat(K, [i for i in o if i != j])).predict_proba(g(j))[:, 1] for j in o])
            s = mk().fit(np.concatenate([g(j) for j in o]), OK).predict_proba(A[k][0] if name == "plain" else Qk[0])[:, 1]; pr[name] = S, s
        base = np.concatenate([A[j][0][:, 2] for j in o]), A[k][0][:, 2]
        for b, i in enumerate(Qk[1]):
            share.append((z[i].mean(), Qk[2][b]))
            for tg in (.9, .95):
                put = lambda n, S, s, w: res.setdefault((n, tg), []).append((ok[i][s[i] >= E.cut(S, OK, w, tg)].sum(), (s[i] >= E.cut(S, OK, w, tg)).sum(), len(i)))
                one = np.ones(len(OK)); pi = Qk[2][b]; w = np.where(Z, pi / Z.mean(), (1 - pi) / (1 - Z.mean()))
                put("readers' confidence", *base, one); put("plain score", *pr["plain"], one); put("score+EM weights", *pr["plain"], w)
                put("batch score", *pr["batch"], one); put("batch+EM weights", *pr["batch"], w)
                t = [E.cut(pr["plain"][0], OK, w, tg)]
    lines = [f"== {mname} batches/block {B} labels {kind} | corr(share, est) {np.corrcoef(np.array(share).T)[0,1]:.2f} mean abs err {np.mean([abs(a-b) for a,b in share]):.3f}"]
    for (n, tg), v in res.items():
        r = np.array([a / b for a, b, c in v if b >= 10]); lines.append(f"  {tg} {n:20s} pooled right {100*sum(a for a,_,_ in v)/max(1,sum(b for _,b,_ in v)):5.1f} accepts {100*sum(b for _,b,_ in v)/sum(c for *_,c in v):5.1f} | batches below target-3: {np.sum(r < tg - .03)}/{len(r)} worst {100*r.min():.1f}")
    return "\n".join(lines)
if __name__ == "__main__":
    with Pool(4) as p: T = p.map(E.table, range(5))
    G = [[g for _, g, _, _ in t] for t in T]
    A = [(*E.feats(T[k], Counter(g for j in range(5) if j != k for g in G[j])), lenient(T[k])) for k in range(5)]
    print("exact", [round(100 * a[1].mean(), 1) for a in A], "with equal forms", [round(100 * a[3].mean(), 1) for a in A], round(100 * np.mean(np.concatenate([a[3] for a in A])), 2))
    with Pool(4) as p: print("\n".join(p.map(evaluate, [(m, B, y) for y in ("forms", "strict") for m in ("lr", "gb") for B in (1, 4)])))
