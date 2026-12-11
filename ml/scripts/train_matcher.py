"""Train the XGBoost pair matcher on synthetic campaigns and compare it with the hand rules.

Usage (VM):
  python scripts/train_matcher.py --train-n 3000 --test-n 1000 --out ~/AASTHA/results/matcher_v1 \
      --model-out src/aastha_ml/case_linking/models/matcher_xgb.json
Pairs = blocking candidates (what the registry would actually compare) + random negatives.
Ground-truth relation per pair is derived from the generator (who the story is about, whose documents
were used, which payment number is listed) - including indirect links (e.g. a stolen document also
matches the original patient's later repeat campaigns).
"""
from __future__ import annotations

import os

os.environ.setdefault("AASTHA_OCR_BACKEND", "none")  # linking only; OCR is benchmarked separately
os.environ["CUDA_VISIBLE_DEVICES"] = ""  # XGBoost 3.x GPU init fails on the MIG slice; this model is small -> CPU
import pickle  # noqa: E402

import argparse  # noqa: E402
import json  # noqa: E402
import random  # noqa: E402
import time  # noqa: E402
from collections import Counter  # noqa: E402
from pathlib import Path  # noqa: E402

import numpy as np  # noqa: E402
import xgboost as xgb  # noqa: E402
from sklearn.metrics import classification_report, confusion_matrix  # noqa: E402

from aastha_ml.case_linking.registry import FEATURES, RELATIONS, CaseRegistry, classify_pair, pair_features  # noqa: E402
from aastha_ml.common.schemas import CampaignIn  # noqa: E402
from aastha_ml.pipeline import Analyzer  # noqa: E402
from aastha_ml.synth.generator import Generator  # noqa: E402


def truth_info(camps) -> dict[str, dict]:
    by_id = {c.campaign_id: c for c in camps}
    info = {}
    for c in camps:
        src = by_id.get(c.linked_to[0]) if c.linked_to else None
        info[c.campaign_id] = {
            "pid": c.patient_id,
            "story": src.patient_id if c.link_type == "duplicate_appeal" and src else c.patient_id,
            "pay": c.payment_number,
            "stolen_from": src.patient_id if c.link_type == "doc_reuse" and src else None,
            "has_docs": bool(c.documents),
        }
    return info


def label(a: dict, b: dict) -> str:
    if (a["stolen_from"] and a["stolen_from"] == b["pid"] and b["has_docs"]) or \
       (b["stolen_from"] and b["stolen_from"] == a["pid"] and a["has_docs"]):
        return "document_reuse"
    if a["pay"] == b["pay"] and a["story"] != b["story"]:
        return "payment_shared"
    if a["story"] == b["story"] and a["pay"] != b["pay"]:
        return "payment_redirect"
    if a["story"] == b["story"]:
        return "same_case_consistent"
    return "none"


def build_pairs(n: int, seed: int, neg_per_case: int = 2):
    camps = Generator(seed=seed).dataset(n)
    info = truth_info(camps)
    an = Analyzer(use_matcher=False)
    reg = CaseRegistry()
    r = random.Random(seed)
    X, y, n_cand = [], [], 0
    for c in camps:
        rec, _, _ = an.build_record(CampaignIn(**c.to_api()))
        cands = reg.candidates(rec)
        n_cand += len(cands)
        others = [k for k in reg.cases if k not in cands]
        negs = r.sample(others, min(neg_per_case, len(others)))
        for cid in list(cands) + negs:
            X.append(pair_features(rec, reg.cases[cid]))
            y.append(label(info[c.campaign_id], info[cid]))
        reg.add(rec, [])
    return X, y, {"campaigns": n, "pairs": len(X), "avg_candidates": round(n_cand / n, 1)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--train-n", type=int, default=3000)
    ap.add_argument("--train-seed", type=int, default=101)
    ap.add_argument("--test-n", type=int, default=1000)
    ap.add_argument("--test-seed", type=int, default=202)
    ap.add_argument("--out", required=True)
    ap.add_argument("--model-out", required=True)
    a = ap.parse_args()
    out = Path(a.out).expanduser()
    out.mkdir(parents=True, exist_ok=True)

    t0 = time.time()
    cache = out / f"pairs_tr{a.train_n}s{a.train_seed}_te{a.test_n}s{a.test_seed}.pkl"
    if cache.exists():  # building pairs takes ~10 min on the loaded VM; reuse across retrains
        Xtr, ytr, info_tr, Xte, yte, info_te = pickle.loads(cache.read_bytes())
    else:
        Xtr, ytr, info_tr = build_pairs(a.train_n, a.train_seed)
        Xte, yte, info_te = build_pairs(a.test_n, a.test_seed)
        cache.write_bytes(pickle.dumps((Xtr, ytr, info_tr, Xte, yte, info_te)))
    print("pairs ready in %.0fs" % (time.time() - t0), info_tr, info_te, flush=True)

    classes = [c for c in RELATIONS if c in set(ytr)]
    cidx = {c: i for i, c in enumerate(classes)}
    to_np = lambda X: np.array([[r[f] for f in FEATURES] for r in X], dtype=np.float32)  # noqa: E731
    Ytr = np.array([cidx[v] for v in ytr])
    # inverse-sqrt class frequency weights: rare fraud relations matter more than the 'none' bulk
    cnt = Counter(Ytr.tolist())
    w = np.array([1 / np.sqrt(cnt[k]) for k in Ytr])
    w *= len(w) / w.sum()

    perm = np.random.default_rng(0).permutation(len(Ytr))
    va, tr = perm[: len(perm) // 5], perm[len(perm) // 5:]
    Xn = to_np(Xtr)
    dtr = xgb.DMatrix(Xn[tr], label=Ytr[tr], weight=w[tr], feature_names=FEATURES)
    dva = xgb.DMatrix(Xn[va], label=Ytr[va], weight=w[va], feature_names=FEATURES)
    params = {"objective": "multi:softprob", "num_class": len(classes), "max_depth": 5, "eta": 0.1,
              "subsample": 0.9, "colsample_bytree": 0.9, "min_child_weight": 2, "eval_metric": "mlogloss",
              "nthread": 4, "seed": 0, "device": "cpu", "tree_method": "hist"}
    booster = xgb.train(params, dtr, num_boost_round=400, evals=[(dva, "val")],
                        early_stopping_rounds=30, verbose_eval=False)

    # ---- test: matcher vs rules on identical pairs ----
    dte = xgb.DMatrix(to_np(Xte), feature_names=FEATURES)
    P = booster.predict(dte, iteration_range=(0, booster.best_iteration + 1))
    pred_ml = [classes[k] if classes[k] == "none" or P[i, k] >= 0.5 else "none"
               for i, k in enumerate(P.argmax(1))]
    pred_rules = [(classify_pair(f) or ("none",))[0] for f in Xte]
    labels = [c for c in RELATIONS if c in set(yte) | set(pred_ml) | set(pred_rules)]
    rep_ml = classification_report(yte, pred_ml, labels=labels, output_dict=True, zero_division=0)
    rep_rules = classification_report(yte, pred_rules, labels=labels, output_dict=True, zero_division=0)
    fraud = [c for c in labels if c not in ("none", "same_case_consistent")]

    def macro(rep, keys):  # only relations that actually occur in the test set
        return round(float(np.mean([rep[k]["f1-score"] for k in keys if k in rep and rep[k]["support"] > 0])), 3)

    imp = booster.get_score(importance_type="gain")
    metrics = {
        "train": info_tr, "test": info_te, "classes": classes, "best_iteration": booster.best_iteration,
        "train_label_counts": dict(Counter(ytr)), "test_label_counts": dict(Counter(yte)),
        "matcher": {k: {m: round(v, 3) for m, v in rep_ml[k].items()} for k in labels},
        "rules": {k: {m: round(v, 3) for m, v in rep_rules[k].items()} for k in labels},
        "macro_f1_links": {"matcher": macro(rep_ml, labels[1:]), "rules": macro(rep_rules, labels[1:])},
        "macro_f1_fraud_relations": {"matcher": macro(rep_ml, fraud), "rules": macro(rep_rules, fraud)},
        "confusion_matcher": {"labels": labels, "matrix": confusion_matrix(yte, pred_ml, labels=labels).tolist()},
        "feature_gain": {k: round(v, 2) for k, v in sorted(imp.items(), key=lambda x: -x[1])},
    }
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2))

    mp = Path(a.model_out)
    mp.parent.mkdir(parents=True, exist_ok=True)
    booster.save_model(str(mp))
    Path(str(mp).replace(".json", ".meta.json")).write_text(json.dumps(
        {"version": "xgb-v1", "features": FEATURES, "classes": classes, "best_iteration": booster.best_iteration,
         "trained_on": f"synthetic n={a.train_n} seed={a.train_seed}", "test_metrics": metrics["macro_f1_links"]},
        indent=2))

    lines = ["# Pair matcher: XGBoost vs hand rules (same test pairs)", "",
             f"Train {info_tr} · Test {info_te}", "",
             f"**Macro F1 over link relations:** matcher {metrics['macro_f1_links']['matcher']} vs rules {metrics['macro_f1_links']['rules']}",
             f"**Macro F1 over fraud relations:** matcher {metrics['macro_f1_fraud_relations']['matcher']} vs rules {metrics['macro_f1_fraud_relations']['rules']}",
             "", "| relation | n | matcher P / R / F1 | rules P / R / F1 |", "|---|---|---|---|"]
    for k in labels:
        m, r_ = rep_ml[k], rep_rules[k]
        lines.append(f"| {k} | {int(m['support'])} | {m['precision']:.3f} / {m['recall']:.3f} / {m['f1-score']:.3f} | "
                     f"{r_['precision']:.3f} / {r_['recall']:.3f} / {r_['f1-score']:.3f} |")
    lines += ["", "Feature importance (gain): " + ", ".join(f"{k} {v}" for k, v in list(metrics["feature_gain"].items())[:8])]
    (out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
