"""Clean rerun, step 3: what to do with a word that the prescription reader has read. Tuned without the test words.

  python gate_eval.py select --dir RESULTS   uses val_*.jsonl and new_*.jsonl, writes gate_protocol.json and gate_models.pkl
  python gate_eval.py final  --dir RESULTS   reads both, scores the 1,115 test words once, writes gate_test.json

A gate decides whether the reader's text is replaced by an entry of a word list. The right strictness depends on how
often words are new, and on how the reader behaves on new words. The validation words cannot show this: they are a
slice of the training sheet, so the reader has seen nearly all of them. The tuning data therefore has two parts:
  known  the 446 validation words, read by the shipped reader
  new    all 4,017 training images, each read by a reader that was trained without this word type (four readers,
         kaggle_reader/job.py) and with a word list that does not contain it
Everything is tuned for a mix with 30% new words. (The share among the test words, 38.7%, was already known from an
earlier version of the project. It is not used.) All comparisons between gates are cross-fitted by word type.
"""
import argparse
import collections
import datetime
import glob
import hashlib
import itertools
import json
import math
import os
import pickle

import numpy as np
from rapidfuzz.distance import Levenshtein
from scipy.optimize import minimize
from scipy.stats import binomtest
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import StandardScaler

NEW_SHARE, SEED, K = 0.3, 7, 5
LEXICONS = ["own", "own+med"]
DELTAS, MARGINS, ETAS = [0.1, 0.15, 0.2, 0.25, 0.3, 0.35, 0.4, 0.5, 0.6], [0.0, 0.05, 0.1], [0.25, 0.45, 0.65]
BONUS, TAUS = [0, 1, 2, 4], [-4, -2, -1, 0, 1, 2, 3, 4, 6, 8, 12]
ORDER = ["raw", "distance", "confusion", "likelihood", "learned", "reranker"]  # simple -> complex


# ---------- data ----------
def load(paths, counts, med, known=True):
    rows = []
    for p in sorted(paths):
        cnt = counts[int(p.split("new_")[1].split(".")[0])] if "new_" in p else counts["all"]
        for x in open(p, encoding="utf-8"):
            r = json.loads(x)
            r.update(gold=r["gold"].lower(), raw=r["nbest"][0][0].lower(), conf=r["nbest"][0][1], known=known, cnt=cnt)
            r["C"] = {"own": r["own"], "own+med": list(dict.fromkeys(r["own"] + r["med"]))}
            r["u"] = {w: Levenshtein.normalized_distance(r["raw"], w) for w in r["ll"]}
            r["is_med"] = med
            rows.append(r)
    assert len({r["image"] for r in rows}) == len(rows), "an image was read twice"
    return rows


def labels():
    """Word counts of the training labels: for the validation words, for each held-out quarter, and for the test words."""
    from trocr_infer import brands, held_types, load_split

    tr, va, _ = load_split()
    low = lambda t: collections.Counter(w.lower() for w in t)  # noqa: E731
    c = {"all": low(tr.Text), "test": low(list(tr.Text) + list(va.Text))}
    for k in range(4):
        held = held_types(tr, k)
        c[k] = collections.Counter({w: n for w, n in c["all"].items() if w not in held})
    return c, {w.lower() for w in brands()}


def score(ok, known, idx=None):
    ok, known = (ok, known) if idx is None else (ok[idx], known[idx])
    return (1 - NEW_SHARE) * ok[known].mean() + NEW_SHARE * ok[~known].mean()


# ---------- distance gates ----------
def confusion_counts(rows):
    c = collections.Counter()
    for r in rows:
        for op in Levenshtein.editops(r["raw"], r["gold"]):
            if op.tag == "replace":
                c[r["raw"][op.src_pos], r["gold"][op.dest_pos]] += 1
    return c


def weighted(a, b, cnt, eta, top):
    """Substitutions that the reader often makes cost less: 1 - eta*log(1+n)/log(1+max n). Normalised by length."""
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            s = 0.0 if x == y else 1 - eta * math.log(1 + cnt.get((x, y), 0)) / top
            cur.append(min(prev[j] + 1, cur[-1] + 1, prev[j - 1] + s))
        prev = cur
    return prev[-1] / max(len(a), len(b))


def nearest(r, lex, dist):
    """Nearest list entry, its distance and the gap to the second nearest. None: nothing to decide."""
    c = r["C"][lex]
    if not r["raw"] or not c or r["raw"] in c:
        return None
    s = sorted((dist(r, w), w) for w in c)
    return s[0][1], s[0][0], s[1][0] - s[0][0] if len(s) > 1 else 1.0


def snap(r, near, delta, margin):
    return near[0] if near and near[1] <= delta and near[2] >= margin else r["raw"]


def plain(r, w):
    return r["u"][w]


def with_confusions(cnt, eta):
    top = math.log(1 + max(cnt.values()))
    return lambda r, w: weighted(r["raw"], w, cnt, eta, top)


# ---------- likelihood gates ----------
def by_ll(r, lex, bonus):
    """List entry that the reader itself finds most likely, plus a bonus for words from the training labels."""
    if not r["raw"] or r["raw"] in r["C"][lex]:
        return None
    c = [(r["ll"][w][0] + bonus * (r["cnt"].get(w, 0) > 0), w) for w in r["C"][lex] if r["u"][w] <= 0.6]
    if not c:
        return None
    s, w = max(c)
    return w, s - r["ll"][r["raw"]][0]


def features(r, lex):
    b = by_ll(r, lex, 0)
    if b is None:
        return None
    w, d = b[0], sorted(r["u"][x] for x in r["C"][lex])
    return w, [b[1], r["u"][w], d[1] - d[0] if len(d) > 1 else 1.0, r["conf"], r["conf"] - r["nbest"][1][1], len(r["raw"]),
               float(r["cnt"].get(w, 0) > 0), float(w in {h.lower() for h, _ in r["nbest"][1:]})]


def fit_learned(rows, w, lex):
    X, y, sw = [], [], []
    for r, wi in zip(rows, w):
        f = features(r, lex)
        if f and (f[0] == r["gold"]) != (r["raw"] == r["gold"]):  # only words where the choice matters
            X.append(f[1])
            y.append(int(f[0] == r["gold"]))
            sw.append(wi)
    sc = StandardScaler().fit(X)
    return sc, LogisticRegression(C=0.1, max_iter=2000).fit(sc.transform(X), y, sample_weight=np.array(sw) / np.mean(sw))


def use_learned(rows, lex, model):
    F = [features(r, lex) for r in rows]
    i = [k for k, f in enumerate(F) if f]
    p = np.zeros(len(rows))
    if i:
        p[i] = model[1].predict_proba(model[0].transform([F[k][1] for k in i]))[:, 1]
    return [F[k][0] if p[k] >= 0.5 else r["raw"] for k, r in enumerate(rows)]


# ---------- reranker: one log-linear score for every candidate, the reader's own text included ----------
def table(rows):
    n, f = max(len(r["ll"]) for r in rows), 7
    X, M, G = np.zeros((len(rows), n, f)), np.zeros((len(rows), n), bool), np.full(len(rows), -1)
    for i, r in enumerate(rows):
        for j, (w, (ll, nt)) in enumerate(r["ll"].items()):
            k = r["cnt"].get(w, 0)
            X[i, j] = [ll / 10, nt / 5, k > 0, math.log(1 + k) / 3, w in r["is_med"], w == r["raw"], r["u"][w]]
            M[i, j] = True
            if w == r["gold"]:
                G[i] = j
    return X, M, G


def probs(T, b):
    z = np.where(T[1], T[0] @ b, -1e9)
    e = np.exp(z - z.max(1, keepdims=True))
    return e / e.sum(1, keepdims=True)


def fit_reranker(T, w, l2=1.0):
    ok = T[2] >= 0
    X, M, G, w = T[0][ok], T[1][ok], T[2][ok], w[ok] / w[ok].mean()
    gold = X[np.arange(len(G)), G]

    def loss(b):
        p = probs((X, M), b)
        return -(w * np.log(p[np.arange(len(G)), G] + 1e-300)).sum() + l2 / 2 * b @ b, \
            (w[:, None] * (np.einsum("ij,ijk->ik", p, X) - gold)).sum(0) + l2 * b

    return minimize(loss, np.zeros(X.shape[2]), jac=True, method="L-BFGS-B").x


def use_reranker(rows, T, b):
    p = probs(T, b)
    return [list(r["ll"])[j] if r["ll"] else "" for r, j in zip(rows, p.argmax(1))], p.max(1)


# ---------- selection on tuning data ----------
def select(a):
    counts, med = labels()
    known = load(glob.glob(f"{a.dir}/val_[0-9].jsonl"), counts, med)
    new = load(glob.glob(f"{a.dir}/new_[0-3].jsonl"), counts, med, known=False)
    assert len(known) == 446 and len(new) == 4017 or a.dry, (len(known), len(new))
    assert all(r["cnt"].get(r["gold"], 0) == 0 for r in new), "a new word is in the word list"
    rows = known + new
    kn, gold, raw = np.array([r["known"] for r in rows]), np.array([r["gold"] for r in rows]), np.array([r["raw"] for r in rows])
    w = np.where(kn, (1 - NEW_SHARE) / kn.sum(), NEW_SHARE / (~kn).sum())
    folds = [(tr, te) for tr, te in GroupKFold(K).split(rows, groups=gold)]
    fold_of = np.zeros(len(rows), int)
    for k, (_, te) in enumerate(folds):
        fold_of[te] = k
    pred, best = {"raw": raw}, {"raw": {}}

    def grid(name, configs, decide):
        """Every setting is one row of decisions. A fold uses the setting that is best on the other folds."""
        D = np.array([[decide(c, i) for i in range(len(rows))] for c in configs])
        S = lambda idx: int(np.argmax([score(d == gold, kn, idx) for d in D]))  # noqa: E731
        out = np.empty(len(rows), object)
        for tr, te in folds:
            out[te] = D[S(tr)][te]
        pred[name], best[name] = out, configs[S(np.arange(len(rows)))]

    N = {x: [nearest(r, x, plain) for r in rows] for x in LEXICONS}
    grid("distance", list(itertools.product(LEXICONS, DELTAS, MARGINS)), lambda c, i: snap(rows[i], N[c[0]][i], c[1], c[2]))
    cnt = [confusion_counts([rows[i] for i in tr]) for tr, _ in folds]
    N = {(e, x): [nearest(r, x, with_confusions(cnt[fold_of[i]], e)) for i, r in enumerate(rows)] for e in ETAS for x in LEXICONS}
    grid("confusion", list(itertools.product(ETAS, LEXICONS, DELTAS, MARGINS)), lambda c, i: snap(rows[i], N[c[0], c[1]][i], c[2], c[3]))
    B = {(x, b): [by_ll(r, x, b) for r in rows] for x in LEXICONS for b in BONUS}
    grid("likelihood", list(itertools.product(LEXICONS, BONUS, TAUS)),
         lambda c, i: B[c[0], c[1]][i][0] if B[c[0], c[1]][i] and B[c[0], c[1]][i][1] >= -c[2] else rows[i]["raw"])
    sub = lambda idx: [rows[i] for i in idx]  # noqa: E731
    cand = {}
    for x in LEXICONS:
        out = np.empty(len(rows), object)
        for tr, te in folds:
            out[te] = use_learned(sub(te), x, fit_learned(sub(tr), w[tr], x))
        cand[x] = out
    x = max(LEXICONS, key=lambda x: score(cand[x] == gold, kn))
    pred["learned"], best["learned"] = cand[x], (x,)
    T, out, pr = table(rows), np.empty(len(rows), object), np.zeros(len(rows))
    part = lambda idx: tuple(t[idx] for t in T)  # noqa: E731
    for tr, te in folds:
        out[te], pr[te] = use_reranker(sub(te), part(te), fit_reranker(part(tr), w[tr]))
    pred["reranker"] = out
    models = {"confusion": confusion_counts(rows), "learned": fit_learned(rows, w, best["learned"][0]), "reranker": fit_reranker(T, w)}
    best["reranker"] = dict(zip(["loglik/10", "tokens/5", "in_training_labels", "log_count/3", "in_medicine_list", "is_reader_text", "distance"], map(float, models["reranker"])))

    ok = {k: v == gold for k, v in pred.items()}
    top = max(ORDER, key=lambda k: score(ok[k], kn))

    def se(k):
        d = ok[top].astype(float) - ok[k]
        return math.sqrt((1 - NEW_SHARE) ** 2 * d[kn].var() / kn.sum() + NEW_SHARE ** 2 * d[~kn].var() / (~kn).sum())

    chosen = next(k for k in ORDER if score(ok[top], kn) - score(ok[k], kn) <= se(k))
    tested = chosen if chosen != "raw" else max(ORDER[1:], key=lambda k: score(ok[k], kn))
    conf = {"raw": np.array([r["conf"] for r in rows]), "reranker": pr}
    cuts = {}
    for name, c in conf.items():
        for t in (0.90, 0.95):
            good = [q for q in np.quantile(c, np.linspace(0, 0.99, 200)) if (w * ok[name])[c >= q].sum() / w[c >= q].sum() >= t]
            cuts[f"{name}@{t}"] = float(min(good)) if good else None
    P = {"created": datetime.datetime.now(datetime.timezone.utc).isoformat(), "known_words": len(known), "new_words": len(new), "new_share": NEW_SHARE,
         "tuning": {k: {"score": float(score(ok[k], kn)), "known": float(ok[k][kn].mean()), "new": float(ok[k][~kn].mean()),
                        "right_reading_changed_to_wrong": float((~ok[k] & ok["raw"])[~kn].sum() / ok["raw"][~kn].sum()), "se_of_difference_to_best": se(k),
                        "setting": best[k] if isinstance(best[k], dict) else list(best[k])} for k in ORDER},
         "gold_among_candidates": {"known": float((T[2] >= 0)[kn].mean()), "new": float((T[2] >= 0)[~kn].mean())},
         "best": top, "chosen": chosen, "rule": "simplest gate whose score is within one standard error (paired) of the best",
         "primary_test": f"{tested} vs raw on the test words, exact match, two-sided exact McNemar; the other gates vs raw with Holm correction",
         "tested": tested, "accept_cutoffs": cuts, "script_sha256": hashlib.sha256(open(__file__, "rb").read()).hexdigest()}
    pickle.dump({"best": best, "models": models}, open(f"{a.dir}/gate_models.pkl", "wb"))
    json.dump(P, open(f"{a.dir}/gate_protocol.json", "w"), indent=2)
    print(json.dumps(P, indent=1))


# ---------- test words, once ----------
def apply(rows, best, models):
    out = {"raw": [r["raw"] for r in rows]}
    for x, name in (("own", "always_snap"), ("own+med", "always_snap_with_medicine_list")):
        out[name] = [snap(r, nearest(r, x, plain), 9, 0) for r in rows]
    x, d, m = best["distance"]
    out["distance"] = [snap(r, nearest(r, x, plain), d, m) for r in rows]
    e, x, d, m = best["confusion"]
    out["confusion"] = [snap(r, nearest(r, x, with_confusions(models["confusion"], e)), d, m) for r in rows]
    x, b, t = best["likelihood"]
    B = [by_ll(r, x, b) for r in rows]
    out["likelihood"] = [q[0] if q and q[1] >= -t else r["raw"] for q, r in zip(B, rows)]
    out["learned"] = use_learned(rows, best["learned"][0], models["learned"])
    out["reranker"], p = use_reranker(rows, table(rows), models["reranker"])
    return {k: np.array(v) for k, v in out.items()}, {"raw": np.array([r["conf"] for r in rows]), "reranker": p}


def exact_p(a, b):
    x, y = int((a & ~b).sum()), int((~a & b).sum())
    return float(binomtest(x, x + y).pvalue) if x + y else 1.0


def final(a):
    dst = f"{a.dir}/gate_test.json"
    if os.path.exists(dst):
        raise SystemExit("gate_test.json exists: the test words were already scored once with this protocol")
    P, pk = json.load(open(f"{a.dir}/gate_protocol.json")), pickle.load(open(f"{a.dir}/gate_models.pkl", "rb"))
    counts, med = labels()
    rows = load(glob.glob(f"{a.dir}/test_[0-9].jsonl"), {"all": counts["test"]}, med)
    assert len(rows) == 1115 or a.dry, len(rows)
    gold = np.array([r["gold"] for r in rows])
    listed, inmed = np.array([g in counts["test"] for g in gold]), np.array([g in med for g in gold])
    groups = {"known": listed, "new": ~listed, "new_in_medicine_list": ~listed & inmed, "new_not_listed": ~listed & ~inmed}
    pred, conf = apply(rows, pk["best"], pk["models"])
    ok, rng, res = {k: v == gold for k, v in pred.items()}, np.random.default_rng(SEED), {}
    draw = rng.integers(0, len(gold), (5000, len(gold)))
    for k, v in pred.items():
        d = ok[k][draw].mean(1) - ok["raw"][draw].mean(1)
        res[k] = {"exact": float(ok[k].mean()), "ci95": [float(q) for q in np.percentile(ok[k][draw].mean(1), [2.5, 97.5])],
                  "gain_ci95": [float(q) for q in np.percentile(d, [2.5, 97.5])],
                  "cer": sum(Levenshtein.distance(p, t) for p, t in zip(v, gold)) / sum(map(len, gold)),
                  "by_group": {g: {"n": int(m.sum()), "exact": float(ok[k][m].mean()) if m.any() else None} for g, m in groups.items()},
                  "changed": int((v != pred["raw"]).sum()), "fixed": int((ok[k] & ~ok["raw"]).sum()), "broken": int((~ok[k] & ok["raw"]).sum()),
                  "p_vs_raw": exact_p(ok[k], ok["raw"])}
    rest = sorted((k for k in res if k not in ("raw", P["tested"])), key=lambda k: res[k]["p_vs_raw"])
    top = 0.0
    for i, k in enumerate(rest):
        top = max(top, min(1.0, res[k]["p_vs_raw"] * (len(rest) - i)))
        res[k]["p_holm"] = top
    accept = {}
    for key, cut in P["accept_cutoffs"].items():
        k = key.split("@")[0]
        if cut is not None:
            m = conf[k] >= cut
            accept[key] = {"cutoff": cut, "accepted": float(m.mean()), "exact_accepted": float(ok[k][m].mean()), "exact_rest": float(ok[k][~m].mean()),
                           "accepted_known": float(m[listed].mean()), "accepted_new": float(m[~listed].mean()),
                           "exact_accepted_known": float(ok[k][m & listed].mean()), "exact_accepted_new": float(ok[k][m & ~listed].mean())}
    curve = {k: [float(ok[k][np.argsort(-conf[k])][: max(1, round(q * len(gold)))].mean()) for q in np.linspace(0.05, 1, 20)] for k in conf}
    runs = {}
    for s in ("1", "2"):  # the same recipe trained again with other seeds, the frozen gates applied unchanged
        if os.path.exists(f"{a.dir}/test_s{s}.jsonl"):
            R = load([f"{a.dir}/test_s{s}.jsonl"], {"all": counts["test"]}, med)
            q, g = apply(R, pk["best"], pk["models"])[0], np.array([r["gold"] for r in R])
            lk = np.array([x in counts["test"] for x in g])
            runs[s] = {k: {"n": len(g), "exact": float((v == g).mean()), "known": float((v == g)[lk].mean()), "new": float((v == g)[~lk].mean()),
                           "p_vs_raw": exact_p(v == g, q["raw"] == g)} for k, v in q.items()}
    out = {"created": datetime.datetime.now(datetime.timezone.utc).isoformat(), "n": len(rows), "chosen": P["chosen"], "tested": P["tested"],
           "word_types": len(set(gold)), "coverage": {"known": float(listed.mean()), "in_medicine_list": float(inmed.mean()), "either": float((listed | inmed).mean())},
           "results": res, "accept_without_review": accept, "accuracy_by_coverage": curve, "other_training_seeds": runs}
    json.dump(out, open(dst, "w"), indent=2)
    with open(f"{a.dir}/gate_test_predictions.csv", "w", encoding="utf-8") as f:
        f.write("image,gold," + ",".join(pred) + "\n")
        q = lambda s: '"' + s.replace('"', '""') + '"'  # noqa: E731
        for i, r in enumerate(rows):
            f.write(",".join([q(r["image"]), q(r["gold"])] + [q(str(pred[k][i])) for k in pred]) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("phase", choices=["select", "final"])
    ap.add_argument("--dir", required=True)
    ap.add_argument("--dry", action="store_true", help="skip the size checks (dry runs on other data)")
    a = ap.parse_args()
    (select if a.phase == "select" else final)(a)
