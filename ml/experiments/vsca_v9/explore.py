"""Exploration on TRAINING blocks only (no test readings are present on the server at this point).

Batch prior: words that recur in an unlabeled batch support each other. CVB0-style leave-one-out counts, open vocabulary through a base measure.
  r_i(w) ~ exp(beta * L_i(w)) * (n_{-i}(w) + a * G(w))^gamma
"""
import itertools, sys, os
from collections import Counter
from multiprocessing import Pool
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../sota_v8"))
import fuse as F, common as C

D = sys.argv[1]
TAGS = ["trocrL", "trocrB", "q3vl4b"]
brand, gen = C.medicines(sys.argv[2]); lists = set(brand) | set(gen)
golds = {}
def table(k):
    return F.rx_table(D, TAGS, f"fold{k}", Counter(), lists)
def prep(T, counts):
    """flat arrays"""
    vocab = {}
    own, wid, L, G, gold, first = [], [], [], [], [], [0]
    N = sum(counts.values())
    for i, (_, g, c, X) in enumerate(T):
        s = X[:, :3].sum(1) / 3
        for w, v in zip(c, s):
            own.append(i); wid.append(vocab.setdefault(w, len(vocab))); L.append(v)
            G.append((counts.get(w, 0) / N, (w in lists) / len(lists), 1.0))
            gold.append(w == g)
        first.append(len(own))
    return dict(own=np.array(own), wid=np.array(wid), L=np.array(L), G=np.array(G), gold=np.array(gold), first=np.array(first), V=len(vocab), n=len(T),
                known=np.array([g in counts for _, g, _, _ in T]))
def soft(s, d):
    m = np.maximum.reduceat(s, d["first"][:-1]); e = np.exp(s - m[d["own"]])
    return e / np.add.reduceat(e, d["first"][:-1])[d["own"]]
def run(d, beta, a, gamma, mix, it=30):
    s0 = beta * d["L"]; r = soft(s0, d)
    G = d["G"] @ np.array(mix)
    if gamma == 0: return r
    for _ in range(it):
        n = np.bincount(d["wid"], r, d["V"])
        r = soft(s0 + gamma * np.log(np.maximum(n[d["wid"]] - r, 0) + a * G), d)
    return r
def outcome(d, r):
    m = np.maximum.reduceat(r, d["first"][:-1])
    idx = np.array([np.argmax(r[a:b]) + a for a, b in zip(d["first"][:-1], d["first"][1:])])
    return d["gold"][idx], m
def aurc(ok, conf):
    o = np.argsort(-conf); return float(np.mean(np.cumsum(~ok[o]) / np.arange(1, len(ok) + 1)))
GRID = [(b, a, g, m) for b in (0.5, 1, 1.5, 2) for a in (0.3, 1, 3, 10, 30, 100) for g in (0.25, 0.5, 1.0) for m in ((1, 0, 1e-6), (.6, .3, 1e-5), (.5, .5, 1e-4), (.3, .3, 1e-3))] + [(b, 1, 0, (1, 0, 0)) for b in (0.5, 1, 1.5, 2)]
def job(args):
    k, g = args; ok, m = outcome(P[k], run(P[k], *g)); return k, g, ok, m
if __name__ == "__main__":
    with Pool(4) as p: T = p.map(table, range(5))
    P = [prep(T[k], Counter(g for j in range(5) if j != k for _, g, _, _ in T[j])) for k in range(5)]
    for k in range(5): print("block", k, "n", P[k]["n"], "new words share", round(1 - P[k]["known"].mean(), 3))
    with Pool(4) as p: R = p.map(job, [(k, g) for k in range(5) for g in GRID], chunksize=8)
    S = {(k, g): (ok, m) for k, g, ok, m in R}
    base = GRID[-3]
    rows = sorted(GRID, key=lambda g: -np.mean(np.concatenate([S[k, g][0] for k in range(5)])))
    for g in rows[:6] + [base]: print(g, [round(100 * S[k, g][0].mean(), 1) for k in range(5)], round(100 * np.mean(np.concatenate([S[k, g][0] for k in range(5)])), 2))
    # honest: settings from the other four blocks
    tot, btot = [], []
    for k in range(5):
        o = [j for j in range(5) if j != k]
        g = max(GRID, key=lambda g: np.mean(np.concatenate([S[j, g][0] for j in o])))
        gc = min(GRID, key=lambda g: aurc(np.concatenate([S[j, g][0] for j in o]), np.concatenate([S[j, g][1] for j in o])))
        ok, m = S[k, g]; b, bm = S[k, base]; kn = P[k]["known"]
        line = [f"block {k} chosen {g} acc {100*ok.mean():.1f} vs {100*b.mean():.1f} | new {100*ok[~kn].mean():.1f} vs {100*b[~kn].mean():.1f} | known {100*ok[kn].mean():.1f} vs {100*b[kn].mean():.1f} | AURC {aurc(ok,m):.4f} vs {aurc(b,bm):.4f} (conf set {aurc(*S[k,gc]):.4f})"]
        for name, gg in (("base", base), ("batch", g), ("batchC", gc)):
            co = np.concatenate([S[j, gg][0] for j in o]); cm = np.concatenate([S[j, gg][1] for j in o]); q = np.argsort(-cm)
            prec = np.cumsum(co[q]) / np.arange(1, len(q) + 1); hit = np.where(prec >= .9)[0][-1]; t = cm[q][hit]
            ac = S[k, gg][1] >= t; line.append(f"{name}: target 90 -> right {100*S[k,gg][0][ac].mean():.1f} accepts {100*ac.mean():.1f}")
        print("\n   ".join(line)); tot.append(ok); btot.append(b)
    a, b = np.concatenate(tot), np.concatenate(btot)
    print("cross-chosen", 100 * a.mean(), "base", 100 * b.mean(), "repaired", int((a & ~b).sum()), "damaged", int((~a & b).sum()))
