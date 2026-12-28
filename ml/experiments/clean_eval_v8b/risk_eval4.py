"""Links and risk scorers of paper version 8, second round: new test blocks for the service with corrected illness reading.

  python risk_eval4.py select --dir RESULTS   training + validation blocks only -> risk_protocol.json, risk_models.pkl
  python risk_eval4.py final  --dir RESULTS   ten new test blocks and new shift blocks, once -> risk_test.json

Why a second round: in the first one (clean_eval_v8/risk_eval3.py, test blocks 17001-17010) honest appeals in Bangla were
flagged more often than honest appeals in Latin letters. The development blocks showed two causes:
  - The service read illness words inside the name of a hospital ("National Institute of Kidney Diseases") as the illness of
    the patient, in Bangla more often than in English. Corrected in document_ai/extract.py.
  - The scorer got the difference of two names by degree, also below the threshold of a warning. Bangla spellings of an
    English name differ a little more, so they counted a little more. Now a pair of names that passes the comparison
    counts nothing, and only the part beyond the threshold is given to the scorer.
Everything else is unchanged: models, settings, selection rule, measures, tuning blocks. The test blocks are new; the blocks of
the first round are not used here. Each campaign is read by three versions of the service, each with a link classifier and
a scorer of its own: the current one, "first_round" (names corrected, illness not), and "earlier_service" (neither).

Blocks (independent registries of 1,000 campaigns, disjoint generator seeds):
  matcher  train 15001-15003, validation 15101
  risk     train 15201-15204, validation 16001-16002   (the matcher never saw these)
  test     20001-20010; shifts 211xx (fault share 5/10/20%), 212xx (honest irregularities x0, x0.5, x2), 213xx (new photographs)

Primary measure: recall at 5% false alarms on honest campaigns, per test block. It does not depend on the
assumed share of faulty campaigns. Operating points (cut-offs) come from the validation blocks only.
"""
import argparse
import datetime
import glob
import hashlib
import json
import os
import pickle

import numpy as np
from scipy.optimize import minimize
from scipy.stats import t as tdist
from scipy.stats import ttest_rel
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score, roc_curve

MATCH_TR, MATCH_VA, RISK_TR, RISK_VA, TEST = [15001, 15002, 15003], [15101], [15201, 15202, 15203, 15204], [16001, 16002], list(range(20001, 20011))
OLD, R1, DEG = "earlier_service", "first_round", "name_by_degree"  # the chosen scorer with other versions of the service or of one input
TAG = {OLD: "_before", R1: "_round1"}
SAME = 0.75  # two names at least this similar raise no warning (risk/scorer.py)
LESS = {"without_amounts": ["amount_ratio"], "without_page_hashes": ["min_doc_hamming", "doc_reused"]}  # link classifier with fewer features
REL = ["none", "same_case_consistent", "document_reuse", "payment_shared", "payment_redirect"]
SEV = {"document_reuse": 0.85, "payment_shared": 0.60, "payment_redirect": 0.65}  # production severities (risk/scorer.py)
CODE = {"document_reuse": "DOCUMENT_REUSED", "payment_shared": "PAYMENT_SHARED", "payment_redirect": "PAYMENT_REDIRECT"}
CHECKS = ["hospital_mismatch", "documents_from_two_hospitals", "amount_excess", "amount_flag", "no_cost_document", "name_difference",
          "name_flag", "diagnosis_mismatch"]
LINKS = [f"{k}_{r}" for r in SEV for k in ("p", "n")]
FEATS = CHECKS + LINKS
FPR = 0.05


def load(d, seed, tag=""):
    b = pickle.load(open(f"{d}/blocks/block_{seed}{tag}.pkl", "rb"))
    assert b["generator"] == "synth_v8" and b["service"] == {"": "current", "_before": "before", "_round1": "round1"}[tag] and b["n"] == 1000
    return b


def best_cut(b, P):
    return max((0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95), key=lambda c: (round(link_scores(b["y"], decide(P, c))["macro_f1"], 4), -abs(c - 0.5)))


def less(b, drop):
    """The same pairs with some features blanked out."""
    return {**b, "X": np.where(np.isin(np.arange(b["X"].shape[1]), [b["features"].index(x) for x in drop]), 0, b["X"]).astype(np.float32)}


# ---------------------------------------------------------------- matcher
def train_matcher(tr, va):
    import xgboost as xgb

    X, y = np.concatenate([b["X"] for b in tr]), np.concatenate([b["y"] for b in tr])
    w = 1 / np.sqrt(np.bincount(y, minlength=5)[y])
    w *= len(w) / w.sum()
    names = tr[0]["features"]
    params = {"objective": "multi:softprob", "num_class": 5, "max_depth": 5, "eta": 0.1, "subsample": 0.9, "colsample_bytree": 0.9,
              "min_child_weight": 2, "eval_metric": "mlogloss", "nthread": 1, "seed": 0, "tree_method": "hist"}
    bst = xgb.train(params, xgb.DMatrix(X, label=y, weight=w, feature_names=names), 400,
                    evals=[(xgb.DMatrix(np.concatenate([b["X"] for b in va]), label=np.concatenate([b["y"] for b in va]), feature_names=names), "val")],
                    early_stopping_rounds=30, verbose_eval=False)
    return bst[: bst.best_iteration + 1]


def link_probs(m, b):
    import xgboost as xgb

    return m.predict(xgb.DMatrix(b["X"], feature_names=b["features"]))


def rule_probs(b):
    from aastha_ml.case_linking.registry import classify_pair

    P = np.zeros((len(b["y"]), 5))
    for i, x in enumerate(b["X"]):
        r = classify_pair(dict(zip(b["features"], map(float, x))))
        k = REL.index(r[0]) if r and r[0] in REL else 0
        P[i, k] = r[1] if k else 1.0
    return P


def decide(P, cut):
    k = P.argmax(1)
    return np.where((k > 0) & (P[np.arange(len(k)), k] >= cut), k, 0)


def link_scores(y, k):
    out = {}
    for j, r in enumerate(REL[1:], 1):
        tp, fp, fn = int(((k == j) & (y == j)).sum()), int(((k == j) & (y != j)).sum()), int(((k != j) & (y == j)).sum())
        out[r] = {"n": tp + fn, "precision": tp / max(1, tp + fp), "recall": tp / max(1, tp + fn), "f1": 2 * tp / max(1, 2 * tp + fp + fn), "fp": fp}
    out["macro_f1"] = float(np.mean([out[r]["f1"] for r in REL[1:]]))
    return out


# ---------------------------------------------------------------- campaign features
def table(b, P, cut, degree=False):
    """degree: the whole difference of two names counts, as in the first round."""
    n, rows, k = b["n"], b["campaigns"], decide(P, cut)
    F, sig = np.zeros((n, len(FEATS))), []
    ix = {f: i for i, f in enumerate(FEATS)}
    for i, r in enumerate(rows):
        s = r["signals"]
        ex = max(0.0, (r["amount_ratio"] or 1.0) - 1.0)
        nd = 0.0 if r["name_sim"] is None else 1 - r["name_sim"] if degree else max(0.0, 1 - r["name_sim"] / SAME)
        F[i, : len(CHECKS)] = ["HOSPITAL_MISMATCH" in s, "DOCS_DIFFERENT_HOSPITALS" in s, min(ex, 2.0), "AMOUNT_EXCEEDS_EVIDENCE" in s,
                               "NO_COST_DOCUMENT" in s, nd, "PATIENT_NAME_MISMATCH" in s,
                               "DIAGNOSIS_MISMATCH" in s]
        sig.append(list(s.items()))
    same = np.zeros(n)
    for r in SEV:
        j = REL.index(r)
        np.maximum.at(F[:, ix[f"p_{r}"]], b["ci"], P[:, j])
        cnt = np.bincount(b["ci"][k == j], minlength=n)
        F[:, ix[f"n_{r}"]] = np.minimum(cnt, 3)
        for i in np.nonzero(cnt)[0]:
            sig[i] += [(CODE[r], SEV[r])] * int(cnt[i])  # production emits one signal per link
    same = np.bincount(b["ci"][k == 1], minlength=n).astype(float)
    y = np.array([r["faulty"] for r in rows], dtype=int)
    return {"F": F, "y": y, "sig": sig, "same": np.minimum(same, 3), "rows": rows}


def cat(ts):
    return {"F": np.concatenate([t["F"] for t in ts]), "y": np.concatenate([t["y"] for t in ts]), "sig": sum([t["sig"] for t in ts], []),
            "same": np.concatenate([t["same"] for t in ts]), "rows": sum([t["rows"] for t in ts], [])}


# ---------------------------------------------------------------- scorers
class Fixed:
    """Noisy-OR (release 0.1) or the hand-set formula shipped as "monce_tri_v3" (release 0.2). Nothing is fitted."""

    def __init__(self, engine):
        self.engine = engine

    def score(self, t):
        from aastha_ml.common.schemas import Signal
        from aastha_ml.risk.scorer import score

        return np.array([score([Signal(code=c, severity=s, message_en="", message_bn="") for c, s in x], engine=self.engine)[0] for x in t["sig"]])


class SignedLogit:
    """Logistic regression whose weights may be forced to be >= 0 (raising any warning can only raise the risk)."""

    def __init__(self, cols=FEATS, C=1.0, signed=True, knots=None, benign=False):
        self.cols, self.C, self.signed, self.knots, self.benign = cols, C, signed, knots, benign

    def design(self, t):
        X = t["F"][:, [FEATS.index(c) for c in self.cols]]
        if self.knots is not None:  # monotone piecewise-linear pieces between fixed knots
            X = np.concatenate([np.clip((X - a) / (b - a), 0, 1) for a, b in self.knots], 1)
        return np.c_[X, -t["same"]] if self.benign else X  # the benign column enters with a minus sign

    def fit(self, t):
        X, y = self.design(t), t["y"]
        self.sd = X.std(0)
        self.sd[self.sd < 1e-9] = 1.0
        Z = X / self.sd

        def loss(w):
            z = Z @ w[1:] + w[0]
            p = 1 / (1 + np.exp(-np.clip(z, -35, 35)))
            f = np.logaddexp(0, z).sum() - z @ y + 0.5 / self.C * w[1:] @ w[1:]
            return f, np.r_[(p - y).sum(), Z.T @ (p - y) + w[1:] / self.C]

        lo = 0.0 if self.signed else None
        r = minimize(loss, np.zeros(Z.shape[1] + 1), jac=True, method="L-BFGS-B", bounds=[(None, None)] + [(lo, None)] * Z.shape[1],
                     options={"maxiter": 1000})
        self.w = r.x
        return self

    def score(self, t):
        z = self.design(t) / self.sd @ self.w[1:] + self.w[0]
        return 1 / (1 + np.exp(-np.clip(z, -35, 35)))


class Trees:
    def __init__(self, lib, mono, depth, n, cols=FEATS):
        self.lib, self.mono, self.depth, self.n, self.ix = lib, mono, depth, n, [FEATS.index(c) for c in cols]

    def fit(self, t):
        mc = [int(self.mono)] * len(self.ix)
        if self.lib == "xgb":
            import xgboost as xgb

            self.m = xgb.XGBClassifier(n_estimators=self.n, max_depth=self.depth, learning_rate=0.05, subsample=0.9, colsample_bytree=0.9,
                                       min_child_weight=5, monotone_constraints=tuple(mc), n_jobs=1, random_state=0)
        elif self.lib == "lgbm":
            import lightgbm as lgb

            self.m = lgb.LGBMClassifier(n_estimators=self.n, max_depth=self.depth, num_leaves=2**self.depth, learning_rate=0.05, min_child_samples=20,
                                        monotone_constraints=mc, n_jobs=1, random_state=0, verbose=-1)
        else:
            self.m = HistGradientBoostingClassifier(max_iter=self.n, max_depth=self.depth, learning_rate=0.05, monotonic_cst=mc, random_state=0)
        self.m.fit(t["F"][:, self.ix], t["y"])
        return self

    def score(self, t):
        return self.m.predict_proba(t["F"][:, self.ix])[:, 1]


class Stack:
    """Five monotone models combined with non-negative weights that sum to one (the design described in v6)."""

    def __init__(self, parts):
        self.parts = parts

    def fit(self, t, folds):
        oof = np.zeros((len(t["y"]), len(self.parts)))
        for tr, te in folds:
            for j, mk in enumerate(self.parts):
                oof[te, j] = mk().fit(take(t, tr)).score(take(t, te))
        y = t["y"]

        def ll(w):
            p = np.clip(oof @ w, 1e-6, 1 - 1e-6)
            return -(y * np.log(p) + (1 - y) * np.log(1 - p)).mean() + 0.015 * w @ w

        k = len(self.parts)
        self.w = minimize(ll, np.full(k, 1 / k), method="SLSQP", bounds=[(0, 1)] * k, constraints={"type": "eq", "fun": lambda w: w.sum() - 1}).x
        self.m, self.parts = [mk().fit(t) for mk in self.parts], None  # the constructors cannot be pickled
        return self

    def score(self, t):
        return np.stack([m.score(t) for m in self.m], 1) @ np.maximum(self.w, 0)


def take(t, idx):
    return {"F": t["F"][idx], "y": t["y"][idx], "same": t["same"][idx], "sig": [t["sig"][i] for i in idx], "rows": [t["rows"][i] for i in idx]}


# ---------------------------------------------------------------- metrics
def recall_at(y, s, fpr=FPR):
    f, r, _ = roc_curve(y, s)
    return float(np.interp(fpr, f, r))


def cutoff(y, s, fpr):
    """Smallest cut-off whose share of honest validation campaigns at or above it is <= fpr."""
    neg = np.sort(s[y == 0])
    k = int(np.floor(fpr * len(neg)))
    return float(np.nextafter(neg[len(neg) - k - 1], 2)) if k < len(neg) else 0.0


def at(y, s, c):
    f = s >= c
    tp, fp, fn = int((f & (y == 1)).sum()), int((f & (y == 0)).sum()), int((~f & (y == 1)).sum())
    return {"recall": tp / max(1, tp + fn), "fpr": fp / max(1, int((y == 0).sum())), "precision": tp / max(1, tp + fp),
            "f1": 2 * tp / max(1, 2 * tp + fp + fn), "flagged_per_1000": 1000 * float(f.mean())}


def ece(y, p, bins=15):
    e, b = 0.0, np.minimum((p * bins).astype(int), bins - 1)
    for k in range(bins):
        m = b == k
        if m.any():
            e += m.mean() * abs(y[m].mean() - p[m].mean())
    return float(e)


def platt(y, s):
    z = np.log(np.clip(s, 1e-6, 1 - 1e-6) / (1 - np.clip(s, 1e-6, 1 - 1e-6)))
    m = LogisticRegression(C=1e6).fit(z[:, None], y)
    return float(m.coef_[0, 0]), float(m.intercept_[0])


def calibrated(ab, s):
    s = np.clip(s, 1e-6, 1 - 1e-6)
    return 1 / (1 + np.exp(-(ab[0] * np.log(s / (1 - s)) + ab[1])))


def script(r):
    return "bangla" if r["lang"] == "bn" else "latin"


def honest_flagged(t, flag, g):
    """Share of the honest campaigns in one script that are flagged."""
    return float(flag[np.array([not r["faulty"] and script(r) == g for r in t["rows"]])].mean())


# ---------------------------------------------------------------- phases
def select(a):
    d = a.dir
    m = train_matcher([load(d, s) for s in MATCH_TR], [load(d, s) for s in MATCH_VA])
    va = load(d, MATCH_VA[0])
    Pv = link_probs(m, va)
    cut = best_cut(va, Pv)
    fewer = {n: train_matcher([less(load(d, s), x) for s in MATCH_TR], [less(va, x)]) for n, x in LESS.items()}
    blocks_tr, blocks_va = [load(d, s) for s in RISK_TR], [load(d, s) for s in RISK_VA]
    parts = [table(b, link_probs(m, b), cut) for b in blocks_tr]
    tr, vt = cat(parts), cat([table(b, link_probs(m, b), cut) for b in blocks_va])
    from twin_test import pair_traces, twin_test

    both = cat([tr, vt])
    twins, traces = twin_test(both["F"], both["rows"], FEATS), pair_traces(blocks_tr + blocks_va)
    size = [len(p["y"]) for p in parts]
    edge = np.cumsum([0] + size)
    folds = [(np.r_[tuple(np.arange(edge[j], edge[j + 1]) for j in range(4) if j != k)], np.arange(edge[k], edge[k + 1])) for k in range(4)]

    def cv(mk):  # leave one training block out
        return float(np.mean([recall_at(tr["y"][te], mk().fit(take(tr, trn)).score(take(tr, te))) for trn, te in folds]))

    KN = [(0.0, 1 / 3), (1 / 3, 2 / 3), (2 / 3, 1.0)]
    CS, TREES = (0.03, 0.1, 0.3, 1.0, 3.0, 10.0, 30.0, 100.0), [(dp, n) for dp in (2, 3, 4, 5) for n in (100, 200, 400, 800)]
    make = {  # family -> constructor(setting, columns)
        "logit_mono": lambda C, cols=FEATS: SignedLogit(cols, C), "logit_free": lambda C, cols=FEATS: SignedLogit(cols, C, signed=False),
        "spline_mono": lambda C, cols=FEATS: SignedLogit(cols, C, knots=KN),
        **{f"{lib}_mono": (lambda h, cols=FEATS, lib=lib: Trees(lib, True, *h, cols)) for lib in ("xgb", "lgbm", "hgb")},
        "xgb_free": lambda h, cols=FEATS: Trees("xgb", False, *h, cols)}
    search = {f: {h: (lambda f=f, h=h: make[f](h)) for h in (CS if f in ("logit_mono", "logit_free", "spline_mono") else TREES)} for f in make}
    models, chosen_h = {"noisy_or": Fixed("noisy_or_v0"), "shipped_formula": Fixed("monce_tri_v3")}, {}
    best = {}
    for name, opts in search.items():
        sc = {h: cv(mk) for h, mk in opts.items()}
        h = max(sc, key=sc.get)
        best[name], chosen_h[name] = opts[h], {"setting": h, "cv_recall_at_5fpr": {str(k): round(v, 4) for k, v in sc.items()}}
        models[name] = opts[h]().fit(tr)
        print(name, h, round(sc[h], 4), flush=True)
    nocost = [c for c in FEATS if c != "no_cost_document"]
    chosen_h["xgb_free"]["cv_without_no_cost_document"] = cv(lambda: make["xgb_free"](chosen_h["xgb_free"]["setting"], nocost))
    models["stack_mono"] = Stack([best[k] for k in ("lgbm_mono", "xgb_mono", "hgb_mono", "logit_mono", "spline_mono")]).fit(tr, folds)
    models["benign_discount"] = SignedLogit(FEATS, chosen_h["logit_mono"]["setting"], benign=True).fit(tr)
    y = vt["y"]
    # the choice: simplest monotone scorer within one standard error of the best validation recall
    order = ["noisy_or", "logit_mono", "spline_mono", "xgb_mono", "lgbm_mono", "hgb_mono", "stack_mono"]  # simple -> complex
    rec = {k: recall_at(y, models[k].score(vt)) for k in order}
    top, n1 = max(order, key=rec.get), int(y.sum())
    se = float(np.sqrt(rec[top] * (1 - rec[top]) / n1))
    pick = next(k for k in order if rec[k] >= rec[top] - se)
    # ablations use the family and setting of the chosen scorer (or of the monotone XGBoost if nothing single and learned was chosen)
    fam = pick if pick in make else "xgb_mono"
    abl = lambda cols, t: make[fam](chosen_h[fam]["setting"], cols).fit(t)  # noqa: E731
    models["checks_only"], models["links_only"] = abl(CHECKS, tr), abl(LINKS, tr)
    rt = cat([table(b, rule_probs(b), 0.5) for b in blocks_tr])  # hand-written link rules instead of the learned matcher
    rv = cat([table(b, rule_probs(b), 0.5) for b in blocks_va])
    models["rules_for_links"] = abl(FEATS, rt)
    vals = {"rules_for_links": rv, DEG: cat([table(b, link_probs(m, b), cut, True) for b in blocks_va])}
    models[DEG] = abl(FEATS, cat([table(b, link_probs(m, b), cut, True) for b in blocks_tr]))
    # the same campaigns as earlier versions of the service read them, each with a link classifier of its own
    others = {}
    for k, tag in TAG.items():
        mo, vo = train_matcher([load(d, s, tag) for s in MATCH_TR], [load(d, s, tag) for s in MATCH_VA]), load(d, MATCH_VA[0], tag)
        c = best_cut(vo, link_probs(mo, vo))
        to, vals[k] = (cat([table(b, link_probs(mo, b), c, True) for b in (load(d, s, tag) for s in q)]) for q in (RISK_TR, RISK_VA))
        models[k] = abl(FEATS, to)
        others[k] = {"matcher": mo, "min_probability": c, "validation": link_scores(vo["y"], decide(link_probs(mo, vo), c))}

    val = {}
    for k, mod in models.items():
        s = mod.score(vals.get(k, vt))
        fs = np.unique(np.quantile(s, np.linspace(0, 1, 400)))
        val[k] = {"recall_at_5fpr": recall_at(y, s), "recall_at_1fpr": recall_at(y, s, 0.01), "auroc": float(roc_auc_score(y, s)),
                  "auprc": float(average_precision_score(y, s)), "cut_f1": float(max(fs, key=lambda c: at(y, s, c)["f1"])),
                  "cut_5fpr": cutoff(y, s, 0.05), "cut_1fpr": cutoff(y, s, 0.01), "platt": platt(y, s)}
    s = models[pick].score(vt)
    tri = {}
    for al in (0.05, 0.10):
        tri[str(al)] = {}
        for g in ("bangla", "latin"):
            gm = np.array([script(r) == g for r in vt["rows"]])
            pos, neg = np.sort(s[gm & (y == 1)]), np.sort(s[gm & (y == 0)])
            lo = pos[max(0, int(np.floor(al * (len(pos) + 1))) - 1)]
            hi = neg[min(len(neg) - 1, int(np.ceil((1 - al) * (len(neg) + 1))) - 1)]
            tri[str(al)][g] = [float(min(lo, hi)), float(hi)]
    prot = {"created": datetime.datetime.now(datetime.timezone.utc).isoformat(), "features": FEATS, "matcher": {
        "trees": m.num_boosted_rounds(), "min_probability": cut, "validation": link_scores(va["y"], decide(Pv, cut)),
        "others": {k: {x: v[x] for x in ("min_probability", "validation")} for k, v in others.items()}}, "round": 2,
        "settings": chosen_h, "stack_weights": dict(zip(["lgbm", "xgb", "hgb", "logit", "spline"], map(float, models["stack_mono"].w))),
        "validation": val, "best_on_validation": top, "one_standard_error": se, "chosen": pick,
        "rule": "simplest monotone scorer within one standard error of the best validation recall at 5% false alarms",
        "three_way_cutoffs": tri, "comparisons": compare(pick, fam), "comparison_of_scripts": "share of honest campaigns flagged by the chosen scorer at the validation cut-off for 5% false alarms: Bangla minus Latin appeals, paired t-test over ten test blocks, in the same Holm correction",
        "ablation_family": fam, "primary": "recall at 5% false alarms, paired t-test over ten test blocks, Holm-corrected",
        "script_sha256": hashlib.sha256(open(__file__, "rb").read()).hexdigest(), "n_validation": len(y), "faulty_validation": n1,
        "twin_test": twins, "pair_traces": traces}
    pickle.dump({"matcher": m, "models": models, "fewer": fewer, "others": {k: v["matcher"] for k, v in others.items()}}, open(f"{d}/risk_models.pkl", "wb"))
    json.dump(prot, open(f"{d}/risk_protocol.json", "w"), indent=2)
    print(json.dumps({k: prot[k] for k in ("matcher", "stack_weights", "best_on_validation", "chosen", "one_standard_error", "three_way_cutoffs")}, indent=1))
    print("twins", json.dumps(twins, indent=1))
    print(json.dumps({k: {m_: round(v[m_], 4) for m_ in ("recall_at_5fpr", "recall_at_1fpr", "auroc", "auprc")} for k, v in val.items()}, indent=1))
    lw = models["logit_mono"]
    print("logit weights per unit:", {f: round(float(w / sd), 2) for f, w, sd in zip(FEATS, lw.w[1:], lw.sd)}, "bias", round(float(lw.w[0]), 2))


def compare(pick, fam):
    """The planned comparisons (written to the protocol before the test blocks are opened)."""
    best_single = fam if fam != "logit_mono" else "xgb_mono"
    c = [["stack_mono", best_single], [best_single, "logit_mono"], [pick, "noisy_or"], [pick, "shipped_formula"], ["xgb_mono", "xgb_free"],
         [fam, "checks_only"], [fam, "links_only"], [fam, "rules_for_links"], [fam, OLD], [fam, R1], [fam, DEG]]
    return [x for i, x in enumerate(c) if x[0] != x[1] and x not in c[:i]]


def ms(v):
    v = np.asarray(v, float)
    h = tdist.ppf(0.975, len(v) - 1) * v.std(ddof=1) / np.sqrt(len(v)) if len(v) > 1 else float("nan")
    return {"mean": float(v.mean()), "sd": float(v.std(ddof=1)) if len(v) > 1 else 0.0, "ci95": [float(v.mean() - h), float(v.mean() + h)]}


def evaluate(models, prot, tabs, other):
    """tabs: per-block campaign tables of the current service; other: name of a scorer -> its own tables."""
    res, per = {}, {}
    for k, mod in models.items():
        v, rows = prot["validation"][k], []
        for i, t in enumerate(tabs):
            t = other[k][i] if k in other else t
            s, y = mod.score(t), t["y"]
            p = calibrated(v["platt"], s)
            rows.append({"recall_at_5fpr": recall_at(y, s), "recall_at_1fpr": recall_at(y, s, 0.01), "auroc": roc_auc_score(y, s),
                         "auprc": average_precision_score(y, s), "brier": float(((p - y) ** 2).mean()), "ece": ece(y, p),
                         **{f"false_alarms_{g}": honest_flagged(t, s >= v["cut_5fpr"], g) for g in ("bangla", "latin")},
                         **{f"{m}@{c}": x for c in ("cut_f1", "cut_5fpr", "cut_1fpr") for m, x in at(y, s, v[c]).items()},
                         **({f"{m}@shipped_0.30": x for m, x in at(y, s, 0.30).items()} if k in ("noisy_or", "shipped_formula") else {})})
        per[k] = rows
        res[k] = {m: ms([r[m] for r in rows]) for m in rows[0]}
    return res, per


def final(a):
    d, dst = a.dir, f"{a.dir}/risk_test.json"
    if os.path.exists(dst):
        raise SystemExit("risk_test.json exists: the test blocks were already scored once with this protocol")
    prot, pk = json.load(open(f"{d}/risk_protocol.json")), pickle.load(open(f"{d}/risk_models.pkl", "rb"))
    m, models, cut = pk["matcher"], pk["models"], prot["matcher"]["min_probability"]
    blocks = [load(d, s) for s in TEST]
    P, R = [link_probs(m, b) for b in blocks], [rule_probs(b) for b in blocks]
    tabs = [table(b, p, cut) for b, p in zip(blocks, P)]
    other = {"rules_for_links": [table(b, r, 0.5) for b, r in zip(blocks, R)], DEG: [table(b, p, cut, True) for b, p in zip(blocks, P)]}
    out = {"created": datetime.datetime.now(datetime.timezone.utc).isoformat(), "chosen": prot["chosen"], "blocks": TEST,
           "campaigns": sum(b["n"] for b in blocks), "faulty": int(sum(t["y"].sum() for t in tabs)), "pairs": int(sum(len(b["y"]) for b in blocks))}
    # --- matcher
    Y = np.concatenate([b["y"] for b in blocks])
    kl, kr = np.concatenate([decide(p, cut) for p in P]), np.concatenate([decide(r, 0.5) for r in R])
    out["matcher"] = {"learned": link_scores(Y, kl), "rules": link_scores(Y, kr),
                      "macro_f1_by_block": {"learned": [link_scores(b["y"], decide(p, cut))["macro_f1"] for b, p in zip(blocks, P)],
                                            "rules": [link_scores(b["y"], decide(r, 0.5))["macro_f1"] for b, r in zip(blocks, R)]}}
    for n, x in LESS.items():
        out["matcher"][n] = link_scores(Y, np.concatenate([decide(link_probs(pk["fewer"][n], less(b, x)), cut) for b in blocks]))
    f = out["matcher"]["macro_f1_by_block"]
    out["matcher"]["paired_t_p"] = float(ttest_rel(f["learned"], f["rules"]).pvalue)
    # --- scorers
    versions = {"current": blocks}
    for k, tag in TAG.items():
        bs, mo, c = [load(d, s, tag) for s in TEST], pk["others"][k], prot["matcher"]["others"][k]["min_probability"]
        Po = [link_probs(mo, b) for b in bs]
        other[k], versions[k] = [table(b, p, c, True) for b, p in zip(bs, Po)], bs
        assert all((a["y"] == b["y"]).all() for a, b in zip(tabs, other[k]))  # the same campaigns
        out["matcher"][k] = link_scores(np.concatenate([b["y"] for b in bs]), np.concatenate([decide(p, c) for p in Po]))
    honest = lambda g: lambda r: not r["faulty"] and script(r) == g  # noqa: E731
    same_words = lambda g: lambda r: honest(g)(r) and "illness_wording" not in r["honest"]  # noqa: E731
    share = lambda bs, f, sel: ms([float(np.mean([f(r) for r in b["campaigns"] if sel(r)])) for b in bs])  # noqa: E731
    warned = lambda code: lambda r: code in r["signals"]  # noqa: E731
    out["name_warnings"] = {n: {"honest_bangla": share(bs, warned("PATIENT_NAME_MISMATCH"), honest("bangla")), "honest_latin": share(bs, warned("PATIENT_NAME_MISMATCH"), honest("latin")),
                                "other_person": share(bs, warned("PATIENT_NAME_MISMATCH"), lambda r: "name_mismatch" in r["faults"])} for n, bs in versions.items()}
    out["illness_warnings"] = {n: {**{f"honest_{g}_wording_unchanged": share(bs, warned("DIAGNOSIS_MISMATCH"), same_words(g)) for g in ("bangla", "latin")},
                                   "other_illness": share(bs, warned("DIAGNOSIS_MISMATCH"), lambda r: "diagnosis_mismatch" in r["faults"]),
                                   **{f"read_correctly_{g}": share(bs, lambda r: r["ok"]["illness"], lambda r, g=g: script(r) == g) for g in ("bangla", "latin")}} for n, bs in versions.items()}
    out["scorers"], per = evaluate(models, prot, tabs, other)
    out["per_block"] = per
    cmp = []
    for x, y in prot["comparisons"]:
        dx = np.array([i["recall_at_5fpr"] - j["recall_at_5fpr"] for i, j in zip(per[x], per[y])])
        cmp.append({"a": x, "b": y, "difference": ms(dx), "p": float(ttest_rel([i["recall_at_5fpr"] for i in per[x]], [j["recall_at_5fpr"] for j in per[y]]).pvalue)
                    if dx.std() > 0 else 1.0})
    for k in (prot["chosen"], OLD, R1, DEG):  # Bangla against Latin; only the first one is a planned test
        x, y = ([r[f"false_alarms_{g}"] for r in per[k]] for g in ("bangla", "latin"))
        e = {"a": f"false alarms of {k}, Bangla", "b": "Latin", "difference": ms(np.subtract(x, y)), "p": float(ttest_rel(x, y).pvalue)}
        out.setdefault("scripts", {})[k] = e
        if k == prot["chosen"]:
            cmp.append(e)
    for rank, i in enumerate(sorted(range(len(cmp)), key=lambda i: cmp[i]["p"])):
        cmp[i]["p_holm"] = min(1.0, max([cmp[i]["p"] * (len(cmp) - rank)] + [cmp[j]["p_holm"] for j in range(len(cmp)) if "p_holm" in cmp[j]]))
    out["comparisons"] = cmp
    # --- who is flagged, at the validation cut-off for 5% false alarms
    T = cat(tabs)
    out["breakdown"] = {}
    for k in dict.fromkeys([prot["chosen"], "noisy_or", "logit_mono", OLD, R1, DEG]):
        fl = models[k].score(cat(other[k]) if k in other else T) >= prot["validation"][k]["cut_5fpr"]
        rows = T["rows"]
        rate = lambda sel: {"n": int(sum(sel)), "flagged": float(fl[np.array(sel)].mean()) if any(sel) else None}  # noqa: E731,B023
        out["breakdown"][k] = {
            "faults": {f: rate([f in r["faults"] for r in rows]) for f in sorted({f for r in rows for f in r["faults"]})},
            "honest": {h: rate([not r["faulty"] and h in r["honest"] for r in rows]) for h in sorted({h for r in rows for h in r["honest"]})}
            | {"none": rate([not r["faulty"] and not r["honest"] for r in rows]), "repeat_appeal": rate([r["link_type"] == "repeat_campaign" for r in rows])},
            "script": {g: {"faulty": rate([r["faulty"] and script(r) == g for r in rows]), "honest": rate([not r["faulty"] and script(r) == g for r in rows])}
                       for g in ("bangla", "latin")}}
    # --- three-way routing with per-script cut-offs from validation
    out["three_way"] = {}
    s = models[prot["chosen"]].score(T)
    g = np.array([script(r) for r in T["rows"]])
    for al, c in prot["three_way_cutoffs"].items():
        lo, hi = np.array([c[x][0] for x in g]), np.array([c[x][1] for x in g])
        low, high = s < lo, s > hi
        out["three_way"][al] = {"low_concern_share": float(low.mean()), "review_share": float((~low & ~high).mean()), "priority_share": float(high.mean()),
                                **{f"{x}_{n}": float(v) for x in ("bangla", "latin") for n, v in (
                                    ("faulty_in_low", low[(g == x) & (T["y"] == 1)].mean()), ("honest_in_priority", high[(g == x) & (T["y"] == 0)].mean()))},
                                "faulty_in_low": float(low[T["y"] == 1].mean()), "honest_in_priority": float(high[T["y"] == 0].mean())}
    # --- monotonicity audit: raise one to three warnings of a random test campaign
    rng, N = np.random.default_rng(0), 100_000
    i, F = rng.integers(0, len(T["y"]), N), T["F"]
    top = F.max(0)
    G = F[i].copy()
    for _ in range(3):
        j, on = rng.integers(0, F.shape[1], N), rng.random(N) < (1.0 if _ == 0 else 0.5)
        r_ = np.arange(N)[on]
        G[r_, j[on]] = G[r_, j[on]] + rng.random(on.sum()) * (top[j[on]] - G[r_, j[on]])
    A, B = {"F": F[i], "same": T["same"][i]}, {"F": G, "same": T["same"][i]}
    out["monotonicity"] = {}
    for k in ("logit_mono", "spline_mono", "xgb_mono", "lgbm_mono", "hgb_mono", "stack_mono", "xgb_free", "logit_free"):
        drop = models[k].score(A) - models[k].score(B)
        out["monotonicity"][k] = {"checks": N, "violations": int((drop > 1e-6).sum()), "largest_drop": float(max(0, drop.max()))}
    # --- fake "same honest case" links added to every faulty campaign
    out["fake_benign_links"] = {}
    for k in ("logit_mono", "benign_discount"):
        c, r = prot["validation"][k]["cut_5fpr"], {}
        for add in (0, 1, 3):
            t = {**T, "same": np.minimum(T["same"] + add * T["y"], 3)}
            r[str(add)] = at(T["y"], models[k].score(t), c)
        rep = np.array([x["link_type"] == "repeat_campaign" for x in T["rows"]])
        r["honest_repeats_flagged"] = float((models[k].score(T)[rep] >= c).mean())
        out["fake_benign_links"][k] = r
    # --- shifts, everything frozen
    out["shifts"] = {}
    for tag in ("p05", "p10", "p20", "n00", "n05", "n20", "r00"):
        bs = [pickle.load(open(p, "rb")) for p in sorted(glob.glob(f"{d}/blocks/block_21*_{tag}.pkl"))]
        assert len(bs) == 3
        ts = [table(b, link_probs(m, b), cut) for b in bs]
        r, _ = evaluate({k: models[k] for k in dict.fromkeys(["noisy_or", "shipped_formula", "logit_mono", "xgb_mono", "stack_mono", prot["chosen"]])}, prot, ts, {})
        ys = np.concatenate([b["y"] for b in bs])
        out["shifts"][tag] = {"blocks": len(bs), "faulty_share": float(np.mean([t["y"].mean() for t in ts])), "scorers": r,
                              "links": {"learned": link_scores(ys, np.concatenate([decide(link_probs(m, b), cut) for b in bs])),
                                        "rules": link_scores(ys, np.concatenate([decide(rule_probs(b), 0.5) for b in bs]))}}
    json.dump(out, open(dst, "w"), indent=2)
    show = ("recall_at_5fpr", "recall_at_1fpr", "auroc", "auprc", "recall@cut_5fpr", "fpr@cut_5fpr", "f1@cut_f1", "fpr@cut_f1", "ece")
    print(json.dumps({k: {x: f"{v[x]['mean']:.4f}±{v[x]['sd']:.4f}" for x in show} for k, v in out["scorers"].items()}, indent=1))
    print(json.dumps({k: out[k] for k in ("matcher", "name_warnings", "illness_warnings", "comparisons", "scripts", "breakdown", "three_way", "monotonicity", "fake_benign_links")}, indent=1))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("phase", choices=["select", "final"])
    ap.add_argument("--dir", required=True)
    a = ap.parse_args()
    (select if a.phase == "select" else final)(a)
