#!/usr/bin/env python3
"""
Project AASTHA — Deep Robustness, Multi-Seed & OOV-Spectrum Sweeps for Novel Architectures
1. MoNCE-Tri 10-Seed x 5-Fold Stratified CV Stability (50 runs) vs Unconstrained LGBM & Noisy-OR
   + Paired Wilcoxon signed-rank test + Graph-Edge Perturbation Resilience Sweep (0%..100% edge drop).
2. CW-ALG Full OOV-Spectrum Dominance Curve (OOV in {0%, 10%, 20%, 30%, 38.65%, 50%, 65%, 80%})
   comparing Raw TrOCR, Unconstrained Snapping, Uniform Gate, and CW-ALG (+Margin Guard)
   + 2D (delta, gamma) Sensitivity Surface.
"""

import json
import math
import time
import warnings
from collections import Counter, defaultdict

import lightgbm as lgb
import numpy as np
import pandas as pd
from scipy import stats
from sklearn.metrics import brier_score_loss, f1_score, roc_auc_score
from sklearn.model_selection import StratifiedKFold

warnings.filterwarnings("ignore")
t0 = time.time()

# ---------------------------------------------------------------------------
# Load eval_v7_predictions.jsonl and build exact signal + evidence-graph matrix
# ---------------------------------------------------------------------------
with open("downloads/eval_v7_predictions.jsonl", "r", encoding="utf-8") as f:
    rows = [json.loads(line) for line in f]

N = len(rows)
cid_to_idx = {r["campaign_id"]: i for i, r in enumerate(rows)}

FIXED_SEV = {
    "DOCUMENT_REUSED": 0.85, "HOSPITAL_MISMATCH": 0.70, "PAYMENT_REDIRECT": 0.65,
    "PATIENT_NAME_MISMATCH": 0.60, "PAYMENT_SHARED": 0.60, "NO_EVIDENCE": 0.50,
    "DIAGNOSIS_MISMATCH": 0.50, "NO_COST_DOCUMENT": 0.25, "DOC_UNREADABLE": 0.20,
}
RISK_SIGNALS = list(FIXED_SEV.keys())[:5] + ["AMOUNT_EXCEEDS_EVIDENCE"] + list(FIXED_SEV.keys())[5:]
K = len(RISK_SIGNALS)

def is_bn_fn(r):
    p = (r.get("claim_fields") or {}).get("patient_name") or ""
    return 1 if any("\u0980" <= c <= "\u09ff" for c in p) else 0

FRAUD_RELS = {"document_reuse", "payment_shared", "payment_redirect"}

def build_graph_features(edge_keep_prob=1.0, seed=0):
    rng_g = np.random.default_rng(seed)
    adj_f = defaultdict(list)
    adj_b = defaultdict(list)
    undir_f = defaultdict(set)
    for i, r in enumerate(rows):
        for m in r.get("matches", []):
            nc = m.get("campaign_id")
            if nc not in cid_to_idx:
                continue
            j = cid_to_idx[nc]
            rel = m.get("relation", "none")
            sc = float(m.get("score", 0.0))
            if rel in FRAUD_RELS:
                if edge_keep_prob < 1.0 and rng_g.random() > edge_keep_prob:
                    continue
                adj_f[i].append((j, rel, sc))
                undir_f[i].add(j); undir_f[j].add(i)
            elif rel == "same_case_consistent":
                adj_b[i].append((j, rel, sc))
    # Component sizes
    comp_sz = np.ones(N)
    vis = set()
    for i in range(N):
        if i in vis: continue
        st, comp = [i], []
        while st:
            u = st.pop()
            if u in vis: continue
            vis.add(u); comp.append(u)
            for v in undir_f[u]:
                if v not in vis: st.append(v)
        for u in comp: comp_sz[u] = float(len(comp))
    Xg = np.zeros((N, 6), dtype=np.float64)
    for i in range(N):
        fe, be = adj_f[i], adj_b[i]
        fd, bd = len(fe), len(be)
        two_h = {n2 for n1, _, _ in fe for n2 in undir_f[n1] if n2 != i}
        Xg[i] = [fd, max((s for _, _, s in fe), default=0.0), comp_sz[i] - 1.0,
                 len(two_h), bd, fd / (fd + bd + 1e-6)]
    return Xg

X_sev = np.zeros((N, K), dtype=np.float64)
y = np.zeros(N, dtype=np.int32)
scores_orig = np.zeros(N, dtype=np.float64)
is_bn = np.zeros(N, dtype=np.int32)

for idx, r in enumerate(rows):
    y[idx] = 1 if len(r.get("faults", [])) > 0 else 0
    scores_orig[idx] = float(r["risk_score"])
    is_bn[idx] = is_bn_fn(r)
    sl = r.get("signals", [])
    pf = 1.0
    for j, s in enumerate(RISK_SIGNALS):
        c = sl.count(s)
        if c > 0 and s in FIXED_SEV:
            es = 1.0 - (1.0 - FIXED_SEV[s]) ** c
            X_sev[idx, j] = es
            pf *= (1.0 - es)
    if "AMOUNT_EXCEEDS_EVIDENCE" in sl:
        ja = RISK_SIGNALS.index("AMOUNT_EXCEEDS_EVIDENCE")
        X_sev[idx, ja] = float(np.clip(1.0 - (1.0 - scores_orig[idx]) / pf if pf > 1e-12 else 0.6, 0.0, 0.99))

X_graph = build_graph_features(1.0)
X_full = np.column_stack([X_sev, scores_orig, X_graph])
mono_full = [1] * K + [1] + [1, 1, 1, 1, -1, 1]
strat_key = y * 2 + is_bn

# ---------------------------------------------------------------------------
# 1. 10-Seed x 5-Fold CV Stability (50 models each) + Paired Wilcoxon Test
# ---------------------------------------------------------------------------
print("=== 1. 10-Seed x 5-Fold CV Stability (MoNCE-Tri vs Unconstrained LGBM) ===")
seeds = list(range(10))
seed_res = {"MoNCE-Tri": [], "Unconstrained_LGBM": []}

for sd in seeds:
    skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=100 + sd)
    oof_m = np.zeros(N)
    oof_u = np.zeros(N)
    for tr, te in skf.split(X_full, strat_key):
        cm = lgb.LGBMClassifier(
            n_estimators=120, max_depth=4, num_leaves=15, learning_rate=0.05,
            min_child_samples=10, subsample=0.85, colsample_bytree=0.85,
            monotone_constraints=mono_full, random_state=sd, verbose=-1
        )
        cm.fit(X_full[tr], y[tr])
        oof_m[te] = cm.predict_proba(X_full[te])[:, 1]

        cu = lgb.LGBMClassifier(
            n_estimators=120, max_depth=4, num_leaves=15, learning_rate=0.05,
            min_child_samples=10, subsample=0.85, colsample_bytree=0.85,
            random_state=sd, verbose=-1
        )
        cu.fit(X_full[tr], y[tr])
        oof_u[te] = cu.predict_proba(X_full[te])[:, 1]

    for label, oof in [("MoNCE-Tri", oof_m), ("Unconstrained_LGBM", oof_u)]:
        pr = (oof >= 0.50).astype(np.int32)
        seed_res[label].append({
            "seed": sd,
            "f1": float(f1_score(y, pr)),
            "auroc": float(roc_auc_score(y, oof)),
            "brier": float(brier_score_loss(y, oof)),
            "fpr": float(np.mean(pr[y == 0])),
        })

def summarize_seeds(lst):
    out = {}
    for k in ["f1", "auroc", "brier", "fpr"]:
        arr = [d[k] for d in lst]
        out[k] = {"mean": round(float(np.mean(arr)), 4), "std": round(float(np.std(arr)), 4)}
    return out

sum_m = summarize_seeds(seed_res["MoNCE-Tri"])
sum_u = summarize_seeds(seed_res["Unconstrained_LGBM"])
w_f1 = stats.wilcoxon([d["f1"] for d in seed_res["MoNCE-Tri"]],
                      [d["f1"] for d in seed_res["Unconstrained_LGBM"]], zero_method="zsplit")
w_brier = stats.wilcoxon([d["brier"] for d in seed_res["MoNCE-Tri"]],
                         [d["brier"] for d in seed_res["Unconstrained_LGBM"]], zero_method="zsplit")
print(f"  MoNCE-Tri (10 seeds)         : F1={sum_m['f1']['mean']:.4f} +/- {sum_m['f1']['std']:.4f}, "
      f"Brier={sum_m['brier']['mean']:.4f} +/- {sum_m['brier']['std']:.4f}, FPR={sum_m['fpr']['mean']*100:.2f}%")
print(f"  Unconstrained LGBM (10 seeds): F1={sum_u['f1']['mean']:.4f} +/- {sum_u['f1']['std']:.4f}, "
      f"Brier={sum_u['brier']['mean']:.4f} +/- {sum_u['brier']['std']:.4f}, FPR={sum_u['fpr']['mean']*100:.2f}%")
print(f"  Wilcoxon p (MoNCE vs Uncon)  : F1 p={w_f1.pvalue:.4f}, Brier p={w_brier.pvalue:.4f}")

# ---------------------------------------------------------------------------
# 2. Graph-Edge Attack Resilience Sweep (0%, 25%, 50%, 75%, 100% fraud-edge drop)
# ---------------------------------------------------------------------------
print("\n=== 2. MoNCE-Tri Graph-Edge Perturbation Resilience ===")
# Train frozen MoNCE-Tri 5-fold CV models on clean graph, test on edge-dropped graphs
skf0 = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
folds = list(skf0.split(X_full, strat_key))
frozen_models = []
for tr, _ in folds:
    cm = lgb.LGBMClassifier(
        n_estimators=120, max_depth=4, num_leaves=15, learning_rate=0.05,
        min_child_samples=10, subsample=0.85, colsample_bytree=0.85,
        monotone_constraints=mono_full, random_state=42, verbose=-1
    )
    cm.fit(X_full[tr], y[tr])
    frozen_models.append(cm)

graph_resilience = []
for drop_pct in [0, 25, 50, 75, 100]:
    keep = 1.0 - drop_pct / 100.0
    f1s, aucs, fprs = [], [], []
    n_rep = 1 if drop_pct in (0, 100) else 10
    for rep in range(n_rep):
        Xg_d = build_graph_features(keep, seed=500 + rep)
        X_d = np.column_stack([X_sev, scores_orig, Xg_d])
        oof_d = np.zeros(N)
        for (_, te), cm in zip(folds, frozen_models):
            oof_d[te] = cm.predict_proba(X_d[te])[:, 1]
        pr_d = (oof_d >= 0.50).astype(np.int32)
        f1s.append(f1_score(y, pr_d))
        aucs.append(roc_auc_score(y, oof_d))
        fprs.append(np.mean(pr_d[y == 0]))
    graph_resilience.append({
        "fraud_edges_dropped_pct": drop_pct,
        "f1_mean": round(float(np.mean(f1s)), 4),
        "auroc_mean": round(float(np.mean(aucs)), 4),
        "fpr_mean": round(float(np.mean(fprs)), 4),
    })
    print(f"  Drop {drop_pct:3d}% fraud edges: F1={np.mean(f1s):.4f}, AUROC={np.mean(aucs):.4f}, FPR={np.mean(fprs)*100:.2f}%")

# ---------------------------------------------------------------------------
# 3. CW-ALG Full OOV-Spectrum Dominance Sweep (0% to 80% OOV!)
# ---------------------------------------------------------------------------
print("\n=== 3. CW-ALG OOV-Spectrum Dominance Sweep (0%..80% OOV, n=1,115) ===")
df_rx = pd.read_csv("downloads/hw_trocr_rxhand_test_preds.csv")
golds = df_rx["gold"].fillna("").astype(str).str.strip().str.lower().tolist()
preds = df_rx["pred"].fillna("").astype(str).str.strip().str.lower().tolist()
N_RX = len(golds)
u_golds = sorted(set(golds))
u_preds = sorted(set(preds))
g2i = {g: i for i, g in enumerate(u_golds)}
p2i = {p: i for i, p in enumerate(u_preds)}
type_counts = Counter(golds)

def align_conf(a, b):
    m, n = len(a), len(b)
    dp = [[0] * (n + 1) for _ in range(m + 1)]
    for i in range(m + 1): dp[i][0] = i
    for j in range(n + 1): dp[0][j] = j
    for i in range(1, m + 1):
        for j in range(1, n + 1):
            dp[i][j] = min(dp[i-1][j]+1, dp[i][j-1]+1, dp[i-1][j-1]+(0 if a[i-1]==b[j-1] else 1))
    i, j = m, n; out = []
    while i > 0 or j > 0:
        if i > 0 and j > 0 and dp[i][j] == dp[i-1][j-1] and a[i-1] == b[j-1]:
            i -= 1; j -= 1
        elif i > 0 and j > 0 and dp[i][j] == dp[i-1][j-1] + 1:
            out.append((a[i-1], b[j-1])); i -= 1; j -= 1
        elif i > 0 and dp[i][j] == dp[i-1][j] + 1:
            i -= 1
        else:
            j -= 1
    return out

def std_lev(a, b):
    if a == b: return 0
    la, lb = len(a), len(b)
    if la == 0: return lb
    if lb == 0: return la
    prev = list(range(lb + 1))
    for i, ca in enumerate(a, 1):
        curr = [i] + [0] * lb
        for j, cb in enumerate(b, 1):
            curr[j] = min(prev[j]+1, curr[j-1]+1, prev[j-1]+(0 if ca==cb else 1))
        prev = curr
    return prev[lb]

def w_lev(a, b, cmap):
    if a == b: return 0.0
    la, lb = len(a), len(b)
    if la == 0: return float(lb)
    if lb == 0: return float(la)
    prev = [float(j) for j in range(lb + 1)]
    for i, ca in enumerate(a, 1):
        curr = [float(i)] + [0.0] * lb
        for j, cb in enumerate(b, 1):
            sc = 0.0 if ca == cb else cmap.get((ca, cb), 1.0)
            curr[j] = min(prev[j]+1.0, curr[j-1]+1.0, prev[j-1]+sc)
        prev = curr
    return prev[lb]

# Precompute OOF fold confusion maps
kf_rx = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
raw_ok = np.array([1 if g == p else 0 for g, p in zip(golds, preds)])
sample_fold = np.zeros(N_RX, dtype=np.int32)
fold_cmaps = {}
for fid, (tr, te) in enumerate(kf_rx.split(np.zeros(N_RX), raw_ok)):
    sample_fold[te] = fid
    cc = Counter()
    for idx in tr:
        for c1, c2 in align_conf(golds[idx], preds[idx]):
            cc[(c1, c2)] += 1; cc[(c2, c1)] += 1
    mc = max(cc.values()) if cc else 1
    fold_cmaps[fid] = {k: round(1.0 - 0.45 * math.log1p(v) / math.log1p(mc), 4) for k, v in cc.items() if v >= 4}

# Precompute standard norm-dist matrix (len(u_preds) x len(u_golds)) & 5 fold weighted matrices
std_norm = np.zeros((len(u_preds), len(u_golds)), dtype=np.float32)
for pi, p in enumerate(u_preds):
    for gi, g in enumerate(u_golds):
        std_norm[pi, gi] = std_lev(p, g) / max(len(p), len(g), 1)

# Precompute weighted norm-dist for each sample i to all u_golds (1115 x 449)
w_norm_sample = np.zeros((N_RX, len(u_golds)), dtype=np.float32)
for i in range(N_RX):
    p = preds[i]
    cm = fold_cmaps[sample_fold[i]]
    for gi, g in enumerate(u_golds):
        w_norm_sample[i, gi] = w_lev(p, g, cm) / max(len(p), len(g), 1)

p_idx_vec = np.array([p2i[p] for p in preds])
g_idx_vec = np.array([g2i[g] for g in golds])
raw_exact_val = float(np.mean(raw_ok))

oov_rates = [0.00, 0.10, 0.20, 0.30, 0.3865, 0.50, 0.65, 0.80]
oov_curve = []
rng_o = np.random.default_rng(2026)

for oov_r in oov_rates:
    n_rep = 1 if oov_r == 0.0 else 15
    ex_unsnap, ex_unif, ex_cwalg = [], [], []
    for rep in range(n_rep):
        if oov_r == 0.0:
            lex_ids = np.arange(len(u_golds))
        else:
            perm = rng_o.permutation(len(u_golds))
            target_in = int(round((1.0 - oov_r) * N_RX))
            cov = 0; kept = []
            for gi in perm:
                if cov >= target_in: break
                kept.append(gi); cov += type_counts[u_golds[gi]]
            lex_ids = np.array(kept, dtype=np.int32)

        # Standard distances
        sub_s = std_norm[p_idx_vec][:, lex_ids]
        b1_s = np.argmin(sub_s, axis=1)
        d1_s = sub_s[np.arange(N_RX), b1_s]
        w1_s = lex_ids[b1_s]

        # Weighted distances (top-2 for margin guard)
        sub_w = w_norm_sample[:, lex_ids]
        part = np.argpartition(sub_w, 1, axis=1)[:, :2]
        d_pair = sub_w[np.arange(N_RX)[:, None], part]
        order = np.argsort(d_pair, axis=1)
        idx1 = part[np.arange(N_RX), order[:, 0]]
        d1_w = d_pair[np.arange(N_RX), order[:, 0]]
        d2_w = d_pair[np.arange(N_RX), order[:, 1]]
        w1_w = lex_ids[idx1]
        margin = d2_w - d1_w

        # Evaluate exact match
        ex_unsnap.append(float(np.mean(w1_s == g_idx_vec)))
        snap_u = (d1_s > 0.0) & (d1_s <= 0.25)
        pred_u_ok = np.where(snap_u, (w1_s == g_idx_vec), raw_ok == 1)
        ex_unif.append(float(np.mean(pred_u_ok)))

        snap_cw = (d1_w > 0.0) & (d1_w <= 0.25) & (margin >= 0.05)
        pred_cw_ok = np.where(snap_cw, (w1_w == g_idx_vec), raw_ok == 1)
        ex_cwalg.append(float(np.mean(pred_cw_ok)))

    oov_curve.append({
        "oov_rate_pct": round(oov_r * 100.0, 2),
        "raw_trocr_exact": round(raw_exact_val, 4),
        "unconstrained_snap_exact": round(float(np.mean(ex_unsnap)), 4),
        "uniform_gate_exact": round(float(np.mean(ex_unif)), 4),
        "cwalg_exact": round(float(np.mean(ex_cwalg)), 4),
        "cwalg_std": round(float(np.std(ex_cwalg)), 4),
    })
    oc = oov_curve[-1]
    print(f"  OOV={oc['oov_rate_pct']:5.1f}%: Raw={oc['raw_trocr_exact']*100:5.2f}% | "
          f"UnconSnap={oc['unconstrained_snap_exact']*100:5.2f}% | "
          f"UnifGate={oc['uniform_gate_exact']*100:5.2f}% | "
          f"CW-ALG={oc['cwalg_exact']*100:5.2f}% (+/-{oc['cwalg_std']*100:.2f}%)")

out_deep = {
    "meta": {"runtime_sec": round(time.time() - t0, 2)},
    "monce_tri_10seed_stability": {
        "monce_tri_summary": sum_m,
        "unconstrained_lgbm_summary": sum_u,
        "wilcoxon_f1_p": round(float(w_f1.pvalue), 5),
        "wilcoxon_brier_p": round(float(w_brier.pvalue), 5),
        "per_seed": seed_res,
    },
    "monce_tri_graph_resilience": graph_resilience,
    "cwalg_oov_spectrum_dominance": oov_curve,
}

out_p = "artifacts/file_generation/ttl=63d/output/AASTHA_Novel_Arch_Deep_Sweeps.json"
with open(out_p, "w", encoding="utf-8") as f:
    json.dump(out_deep, f, indent=2)
print(f"\n[DONE] Saved {out_p} in {time.time() - t0:.2f}s")
