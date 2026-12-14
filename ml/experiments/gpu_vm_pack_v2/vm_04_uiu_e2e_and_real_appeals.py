#!/usr/bin/env python3
"""
Project AASTHA — Turnkey H200 / `uiu` VM Runner Script 04 (v2)
==============================================================
Unified VM execution harness covering BOTH hardware-bound and private-data runs
specified in `CLAUDE_VM_EXECUTION_BRIEF.md` and `proposal.md`:

  Mode (a) `latency` -> `uiu_latency_benchmark.json`
    Live FastAPI + OCR + BanglaBERT NER + XGBoost (`xgb-v1`) + MoNCE-Tri + CW-ALG
    end-to-end latency profiling (p50, p95, p99, mean, std, min, max), per-stage
    breakdown, script split (bangla_script vs. latin_banglish), and RSS memory
    (idle_mb, peak_mb, post_run_mb).

  Mode (b) `real_appeals` -> `h200_real_appeals_eval.json`
    Frozen evaluation of Noisy-OR (tau=0.30), Platt-calibrated (frozen from synthetic CV),
    and MoNCE-Tri (17-feature monotonic LightGBM + Script-Stratified Mondrian 3-Way
    Conformal Triage at alpha=3%) on de-identified real Bangladeshi medical appeals.
    STRICT ZERO-PII GUARANTEE: never logs patient names, phone numbers, bKash/Nagad
    numbers, NIDs, or raw text snippets; enforces recursive PII key check before writing.

Author: Swagotam Malakar (Department of Computer Science and Engineering,
        United International University, Dhaka 1212, Bangladesh)
Date:   2026-12-14

Usage:
  # Run 1: Live CPU Latency & RSS on `uiu`
  python3 vm_04_uiu_e2e_and_real_appeals.py --mode latency \
      --base_url http://127.0.0.1:8000 --runs 20 --out_latency uiu_latency_benchmark.json

  # Run 2: De-Identified Real Appeals Evaluation on H200
  python3 vm_04_uiu_e2e_and_real_appeals.py --mode real_appeals \
      --train_synth downloads/eval_v7_predictions.jsonl \
      --real_eval data/real_appeals.jsonl \
      --out_real h200_real_appeals_eval.json
"""

from __future__ import annotations

import argparse
import datetime
import json
import math
import os
import platform
import resource
import statistics
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np


# =============================================================================
# 1. Shared Constants, Reproducibility & Zero-PII Guard
# =============================================================================

FIXED_SEV = {
    "DOCUMENT_REUSED": 0.85,
    "HOSPITAL_MISMATCH": 0.70,
    "PAYMENT_REDIRECT": 0.65,
    "PATIENT_NAME_MISMATCH": 0.60,
    "PAYMENT_SHARED": 0.60,
    "NO_EVIDENCE": 0.50,
    "DIAGNOSIS_MISMATCH": 0.50,
    "NO_COST_DOCUMENT": 0.25,
    "DOC_UNREADABLE": 0.20,
}
RISK_SIGNALS = (
    list(FIXED_SEV.keys())[:5]
    + ["AMOUNT_EXCEEDS_EVIDENCE"]
    + list(FIXED_SEV.keys())[5:]
)
FRAUD_RELS = {"document_reuse", "payment_shared", "payment_redirect"}

# Exact 17-feature monotonicity constraints from proposal.md §5.1:
# [10 signal severities (+1), noisy_or_score (+1),
#  fraud_deg (+1), max_fraud_score (+1), fraud_comp_size-1 (+1),
#  two_hop_fraud_neighbors (+1), benign_deg (-1), fraud_edge_ratio (+1)]
MONCE_TRI_CONSTRAINTS = [1] * len(RISK_SIGNALS) + [1] + [1, 1, 1, 1, -1, 1]

FORBIDDEN_PII_KEYS = {
    "patient_name",
    "phone",
    "phone_number",
    "mobile",
    "bkash",
    "nagad",
    "rocket",
    "nid",
    "national_id",
    "appeal_text",
    "raw_text",
    "ocr_text",
    "email",
    "address",
}


def assert_zero_pii_output(obj: Any, path: str = "root") -> None:
    """Recursively verify that no forbidden PII key appears in any output artifact."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if str(k).lower() in FORBIDDEN_PII_KEYS:
                raise ValueError(f"ZERO-PII VIOLATION: forbidden key '{k}' found at {path}.{k}")
            assert_zero_pii_output(v, f"{path}.{k}")
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            assert_zero_pii_output(item, f"{path}[{idx}]")


def collect_hardware_metadata() -> Dict[str, Any]:
    """Collect exact hardware, OS, Python, library versions, and git SHA."""
    info: Dict[str, Any] = {
        "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "os_kernel": platform.platform(),
        "machine": platform.machine(),
        "processor": platform.processor() or "unknown",
        "logical_cores": os.cpu_count() or 1,
        "python_version": sys.version.split()[0],
    }
    try:
        info["git_sha"] = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], stderr=subprocess.DEVNULL, text=True
        ).strip()
    except Exception:
        info["git_sha"] = "unavailable"

    # Total RAM (GB) from /proc/meminfo on Linux
    try:
        with open("/proc/meminfo", "r", encoding="utf-8") as f:
            for line in f:
                if line.startswith("MemTotal:"):
                    kb = int(line.split()[1])
                    info["total_ram_gb"] = round(kb / (1024 * 1024), 2)
                    break
    except Exception:
        info["total_ram_gb"] = None

    for pkg in ("numpy", "scipy", "sklearn", "lightgbm", "xgboost", "torch", "onnxruntime"):
        try:
            mod = __import__(pkg)
            info[f"{pkg}_version"] = getattr(mod, "__version__", "unknown")
        except ImportError:
            info[f"{pkg}_version"] = "not_installed"
    return info


# =============================================================================
# 2. Pure-NumPy Core Math for Latency Stats, MoNCE-Tri Features & Mondrian CP
# =============================================================================

def summarize_latencies_ms(values_ms: Sequence[float]) -> Dict[str, float]:
    """Compute p50, p95, p99, mean, std, min, max, n_runs."""
    if not values_ms:
        return {
            "n_runs": 0, "p50": 0.0, "p95": 0.0, "p99": 0.0,
            "mean": 0.0, "std": 0.0, "min": 0.0, "max": 0.0,
        }
    arr = np.sort(np.asarray(values_ms, dtype=np.float64))
    n = len(arr)
    return {
        "n_runs": int(n),
        "p50": round(float(np.percentile(arr, 50)), 2),
        "p95": round(float(np.percentile(arr, 95)), 2),
        "p99": round(float(np.percentile(arr, 99)), 2),
        "mean": round(float(np.mean(arr)), 2),
        "std": round(float(np.std(arr, ddof=1)) if n > 1 else 0.0, 2),
        "min": round(float(arr[0]), 2),
        "max": round(float(arr[-1]), 2),
    }


def extract_monce_tri_features(rows: Sequence[Dict[str, Any]]) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """
    Extract the 17-dim MoNCE-Tri feature matrix:
      [10 signal severities, noisy_or_score, 6 inductive evidence-graph features]
    Returns (X, y, is_bangla_script, noisy_or_scores).
    """
    n = len(rows)
    cid2i = {r.get("campaign_id", f"row_{i}"): i for i, r in enumerate(rows)}
    adj_f: Dict[int, List[Tuple[int, str, float]]] = defaultdict(list)
    adj_b: Dict[int, List[Tuple[int, str, float]]] = defaultdict(list)
    undir_f: Dict[int, set] = defaultdict(set)

    for i, r in enumerate(rows):
        for m in r.get("matches", []):
            nc = m.get("campaign_id")
            if nc not in cid2i:
                continue
            j = cid2i[nc]
            rel = str(m.get("relation", "none"))
            sc = float(m.get("score", 0.0))
            if rel in FRAUD_RELS:
                adj_f[i].append((j, rel, sc))
                undir_f[i].add(j)
                undir_f[j].add(i)
            elif rel == "same_case_consistent":
                adj_b[i].append((j, rel, sc))

    comp_sz = np.ones(n, dtype=np.float64)
    vis = set()
    for i in range(n):
        if i in vis:
            continue
        stack, comp = [i], []
        while stack:
            u = stack.pop()
            if u in vis:
                continue
            vis.add(u)
            comp.append(u)
            for v in undir_f[u]:
                if v not in vis:
                    stack.append(v)
        for u in comp:
            comp_sz[u] = float(len(comp))

    x_sev = np.zeros((n, len(RISK_SIGNALS)), dtype=np.float64)
    x_g = np.zeros((n, 6), dtype=np.float64)
    y = np.zeros(n, dtype=np.int64)
    sc_orig = np.zeros(n, dtype=np.float64)
    is_bn = np.zeros(n, dtype=np.int64)

    for idx, r in enumerate(rows):
        if "verifier_flag" in r:
            y[idx] = int(r["verifier_flag"])
        elif isinstance(r.get("gold"), dict) and "verifier_flag" in r["gold"]:
            y[idx] = int(r["gold"]["verifier_flag"])
        else:
            y[idx] = 1 if len(r.get("faults", [])) > 0 else 0

        sc_orig[idx] = float(r.get("risk_score", 0.0))

        # Script detection without persisting any PII
        lang = str(r.get("language", r.get("script", ""))).lower()
        if lang in ("bn", "bangla", "bengali"):
            is_bn[idx] = 1
        elif lang in ("en", "latin", "banglish"):
            is_bn[idx] = 0
        else:
            pname = str((r.get("claim_fields") or {}).get("patient_name") or "")
            is_bn[idx] = 1 if any("\u0980" <= c <= "\u09ff" for c in pname) else 0

        sl = list(r.get("signals", []))
        pf = 1.0
        for j, sig in enumerate(RISK_SIGNALS):
            cnt = sl.count(sig)
            if cnt > 0 and sig in FIXED_SEV:
                es = 1.0 - (1.0 - FIXED_SEV[sig]) ** cnt
                x_sev[idx, j] = es
                pf *= (1.0 - es)
        if "AMOUNT_EXCEEDS_EVIDENCE" in sl:
            ja = RISK_SIGNALS.index("AMOUNT_EXCEEDS_EVIDENCE")
            val = 1.0 - (1.0 - sc_orig[idx]) / pf if pf > 1e-12 else 0.60
            x_sev[idx, ja] = float(np.clip(val, 0.0, 0.99))

        fe, be = adj_f[idx], adj_b[idx]
        fd, bd = len(fe), len(be)
        two_h = {n2 for n1, _, _ in fe for n2 in undir_f[n1] if n2 != idx}
        x_g[idx] = [
            float(fd),
            max((s for _, _, s in fe), default=0.0),
            comp_sz[idx] - 1.0,
            float(len(two_h)),
            float(bd),
            fd / (fd + bd + 1e-6),
        ]

    X = np.column_stack([x_sev, sc_orig, x_g])
    return X, y, is_bn, sc_orig


def fit_mondrian_conformal_thresholds(
    cal_probs: np.ndarray,
    cal_y: np.ndarray,
    cal_is_bn: np.ndarray,
    alpha: float = 0.03,
    low_alpha: float = 0.03,
) -> Dict[str, float]:
    """
    Script-Stratified Mondrian 3-Way Conformal Triage (proposal.md §5.1):
      q_{alpha, g} = Quantile(S_{clean, g}, ceil((n_g + 1) * (1 - alpha)) / n_g)
      q_low        = Quantile(S_{pos}, floor((n_pos + 1) * low_alpha) / n_pos)
    """
    def _upper_q(scores: np.ndarray, a: float) -> float:
        n = len(scores)
        if n == 0:
            return 0.5
        level = min(1.0, math.ceil((n + 1) * (1.0 - a)) / n)
        return float(np.quantile(scores, level, method="higher"))

    def _lower_q(scores: np.ndarray, a: float) -> float:
        n = len(scores)
        if n == 0:
            return 0.05
        level = max(0.0, math.floor((n + 1) * a) / n)
        return float(np.quantile(scores, level, method="lower"))

    s_clean_bn = cal_probs[(cal_y == 0) & (cal_is_bn == 1)]
    s_clean_lat = cal_probs[(cal_y == 0) & (cal_is_bn == 0)]
    s_pos = cal_probs[cal_y == 1]

    return {
        "alpha": alpha,
        "q_upper_bangla": round(_upper_q(s_clean_bn, alpha), 6),
        "q_upper_latin": round(_upper_q(s_clean_lat, alpha), 6),
        "q_low_approve": round(_lower_q(s_pos, low_alpha), 6),
    }


def apply_mondrian_3way_triage(
    probs: np.ndarray,
    is_bn: np.ndarray,
    thresholds: Dict[str, float],
) -> List[str]:
    """Assign each campaign to AUTO_FLAG, AUTO_APPROVE, or HUMAN_REVIEW."""
    decisions: List[str] = []
    q_bn = thresholds["q_upper_bangla"]
    q_lat = thresholds["q_upper_latin"]
    q_lo = thresholds["q_low_approve"]
    for p, bn in zip(probs, is_bn):
        q_hi = q_bn if int(bn) == 1 else q_lat
        if float(p) > q_hi:
            decisions.append("AUTO_FLAG")
        elif float(p) < q_lo:
            decisions.append("AUTO_APPROVE")
        else:
            decisions.append("HUMAN_REVIEW")
    return decisions


def compute_binary_metrics_suite(
    y_true: np.ndarray,
    probs: np.ndarray,
    threshold: float = 0.50,
    n_bins: int = 15,
) -> Dict[str, Any]:
    """Compute precision, recall, F1, AUROC, AUPRC, clean FPR, Brier, ECE, TP/FP/TN/FN."""
    yt = np.asarray(y_true, dtype=np.int64)
    p = np.clip(np.asarray(probs, dtype=np.float64), 0.0, 1.0)
    preds = (p >= threshold).astype(np.int64)

    tp = int(np.sum((yt == 1) & (preds == 1)))
    fp = int(np.sum((yt == 0) & (preds == 1)))
    tn = int(np.sum((yt == 0) & (preds == 0)))
    fn = int(np.sum((yt == 1) & (preds == 0)))

    prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (2.0 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
    clean_fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0
    brier = float(np.mean((p - yt.astype(np.float64)) ** 2))

    # 15-bin ECE
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    n = len(yt)
    for b in range(n_bins):
        lo, hi = edges[b], edges[b + 1]
        mask = (p >= lo) & (p <= hi) if b == 0 else (p > lo) & (p <= hi)
        cnt = int(np.sum(mask))
        if cnt > 0:
            ece += (cnt / n) * abs(float(np.mean(yt[mask])) - float(np.mean(p[mask])))

    auroc, auprc = None, None
    try:
        from sklearn.metrics import average_precision_score, roc_auc_score
        if len(set(yt.tolist())) == 2:
            auroc = round(float(roc_auc_score(yt, p)), 6)
            auprc = round(float(average_precision_score(yt, p)), 6)
    except Exception:
        pass

    return {
        "precision": round(prec, 6),
        "recall": round(rec, 6),
        "f1": round(f1, 6),
        "auroc": auroc,
        "auprc": auprc,
        "clean_fpr": round(clean_fpr, 6),
        "brier": round(brier, 6),
        "ece": round(ece, 6),
        "tp": tp,
        "fp": fp,
        "tn": tn,
        "fn": fn,
    }


def compute_script_disparity(
    y_true: np.ndarray,
    preds: np.ndarray,
    is_bn: np.ndarray,
    rows: Sequence[Dict[str, Any]],
) -> Dict[str, Any]:
    """Compute Bangla vs. Latin/Banglish clean FPR disparity + Fisher exact p-value."""
    bn_clean_mask = (y_true == 0) & (is_bn == 1)
    lat_clean_mask = (y_true == 0) & (is_bn == 0)

    bn_fp = int(np.sum(preds[bn_clean_mask] == 1))
    bn_tn = int(np.sum(preds[bn_clean_mask] == 0))
    lat_fp = int(np.sum(preds[lat_clean_mask] == 1))
    lat_tn = int(np.sum(preds[lat_clean_mask] == 0))

    bn_fpr = bn_fp / max(bn_fp + bn_tn, 1)
    lat_fpr = lat_fp / max(lat_fp + lat_tn, 1)

    fisher_p = None
    try:
        from scipy.stats import fisher_exact
        _, pval = fisher_exact([[bn_fp, bn_tn], [lat_fp, lat_tn]])
        fisher_p = round(float(pval), 6)
    except Exception:
        pass

    # Top triggering signals among false positives
    bn_fp_sigs: Counter = Counter()
    lat_fp_sigs: Counter = Counter()
    for idx, r in enumerate(rows):
        if y_true[idx] == 0 and preds[idx] == 1:
            target = bn_fp_sigs if is_bn[idx] == 1 else lat_fp_sigs
            for s in r.get("signals", []):
                target[str(s)] += 1

    return {
        "bangla_clean_n": int(bn_fp + bn_tn),
        "bangla_clean_fpr": round(bn_fpr, 6),
        "latin_clean_n": int(lat_fp + lat_tn),
        "latin_clean_fpr": round(lat_fpr, 6),
        "fpr_gap_pp": round((bn_fpr - lat_fpr) * 100.0, 4),
        "fisher_exact_p": fisher_p,
        "top_fp_signals_bangla": dict(bn_fp_sigs.most_common(5)),
        "top_fp_signals_latin": dict(lat_fp_sigs.most_common(5)),
    }


# =============================================================================
# 3. Mode (a): Live FastAPI + OCR + NER + MoNCE-Tri + CW-ALG Latency Benchmark
# =============================================================================

def _read_process_rss_mb() -> float:
    """Return current process RSS in MB."""
    try:
        with open("/proc/self/status", "r", encoding="utf-8") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    return round(int(line.split()[1]) / 1024.0, 2)
    except Exception:
        pass
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0, 2)


def _docker_rss_mb(container: str) -> Optional[float]:
    """Query live Docker container RSS (MB) if running inside Docker on `uiu`."""
    try:
        out = subprocess.check_output(
            ["docker", "stats", "--no-stream", "--format", "{{.MemUsage}}", container],
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        # Format: "512.4MiB / 15.6GiB"
        used = out.split("/")[0].strip()
        if used.endswith("GiB"):
            return round(float(used[:-3]) * 1024.0, 2)
        if used.endswith("MiB"):
            return round(float(used[:-3]), 2)
        if used.endswith("KiB"):
            return round(float(used[:-3]) / 1024.0, 2)
    except Exception:
        return None
    return None


def _http_json(url: str, payload: Optional[Dict[str, Any]] = None, timeout: int = 120) -> Tuple[float, Dict[str, Any]]:
    t0 = time.perf_counter()
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    else:
        req = urllib.request.Request(url)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    dt_ms = (time.perf_counter() - t0) * 1000.0
    return dt_ms, body


def default_latency_payloads() -> List[Tuple[str, Dict[str, Any]]]:
    """Synthetic representative Bangla-script and Latin/Banglish payloads (zero real PII)."""
    return [
        (
            "bangla_script",
            {
                "campaign_id": "bench_bn_001",
                "appeal_text": "ঢাকা মেডিকেল কলেজ হাসপাতালে ক্যান্সার চিকিৎসার জন্য ৩,৫০,০০০ টাকা প্রয়োজন।",
                "documents": [{"doc_type": "cost_estimate", "text": "Dhaka Medical College Hospital Total 350000 BDT"}],
            },
        ),
        (
            "latin_banglish",
            {
                "campaign_id": "bench_lat_001",
                "appeal_text": "Urgent kidney dialysis at Square Hospital Dhaka. Need 250000 BDT for treatment.",
                "documents": [{"doc_type": "cost_estimate", "text": "Square Hospital Dhaka Estimate 250000 BDT"}],
            },
        ),
    ]


def run_latency_benchmark(args: argparse.Namespace) -> Dict[str, Any]:
    base = args.base_url.rstrip("/")
    health_ms, health_body = _http_json(f"{base}/health", timeout=30)

    idle_rss = _docker_rss_mb(args.docker_container) or _read_process_rss_mb()
    peak_rss = idle_rss

    payloads = default_latency_payloads()
    # 2 warmup runs (not timed)
    for w_idx in range(args.warmup_runs):
        _, p = payloads[w_idx % len(payloads)]
        _http_json(f"{base}{args.endpoint}", payload=p, timeout=120)

    e2e_ms: List[float] = []
    by_script: Dict[str, List[float]] = {"bangla_script": [], "latin_banglish": []}
    stage_timings: Dict[str, List[float]] = defaultdict(list)

    for r_idx in range(args.runs):
        script_key, payload = payloads[r_idx % len(payloads)]
        dt_ms, body = _http_json(f"{base}{args.endpoint}", payload=payload, timeout=120)
        e2e_ms.append(dt_ms)
        by_script[script_key].append(dt_ms)

        # Capture server-reported stage timings if exposed in response
        timings = body.get("stage_timings_ms") or body.get("timings_ms") or {}
        if isinstance(timings, dict):
            for st_name, st_val in timings.items():
                if isinstance(st_val, (int, float)):
                    stage_timings[str(st_name)].append(float(st_val))

        cur_rss = _docker_rss_mb(args.docker_container) or _read_process_rss_mb()
        if cur_rss > peak_rss:
            peak_rss = cur_rss

    post_rss = _docker_rss_mb(args.docker_container) or _read_process_rss_mb()

    out = {
        "experiment": "AASTHA_UIU_Live_E2E_Latency_v2",
        "base_url": base,
        "endpoint": args.endpoint,
        "health_check_ms": round(health_ms, 2),
        "health_status": health_body.get("status", "ok") if isinstance(health_body, dict) else "ok",
        "hardware": collect_hardware_metadata(),
        "end_to_end_ms": summarize_latencies_ms(e2e_ms),
        "stage_breakdown_ms": {k: summarize_latencies_ms(v) for k, v in sorted(stage_timings.items())},
        "memory_rss_mb": {
            "source": "docker_stats" if _docker_rss_mb(args.docker_container) is not None else "process_rss",
            "idle_mb": idle_rss,
            "peak_mb": peak_rss,
            "post_run_mb": post_rss,
        },
        "split_by_script": {
            "bangla_script": summarize_latencies_ms(by_script["bangla_script"]),
            "latin_banglish": summarize_latencies_ms(by_script["latin_banglish"]),
        },
    }
    assert_zero_pii_output(out)
    out_path = Path(args.out_latency)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"[DONE] Wrote live latency benchmark to {out_path}")
    return out


# =============================================================================
# 4. Mode (b): Frozen Real Bangladeshi Appeals Evaluation (H200 VM)
# =============================================================================

def run_real_appeals_evaluation(args: argparse.Namespace) -> Dict[str, Any]:
    import lightgbm as lgb
    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import StratifiedKFold

    tr_rows = [json.loads(l) for l in Path(args.train_synth).open("r", encoding="utf-8") if l.strip()]
    re_rows = [json.loads(l) for l in Path(args.real_eval).open("r", encoding="utf-8") if l.strip()]

    X_tr, y_tr, bn_tr, sc_tr = extract_monce_tri_features(tr_rows)
    X_re, y_re, bn_re, sc_re = extract_monce_tri_features(re_rows)

    # 1. Frozen Noisy-OR (tau = 0.30)
    m_noisy_or = compute_binary_metrics_suite(y_re, sc_re, threshold=0.30)

    # 2. Frozen Platt Scaling (fitted strictly on synthetic training set; NEVER refitted on real)
    platt = LogisticRegression(C=1.0, solver="lbfgs")
    platt.fit(sc_tr.reshape(-1, 1), y_tr)
    re_platt_probs = platt.predict_proba(sc_re.reshape(-1, 1))[:, 1]
    m_platt = compute_binary_metrics_suite(y_re, re_platt_probs, threshold=0.50)

    # 3. Frozen MoNCE-Tri (17-feature Monotonic LightGBM + OOF Mondrian Conformal thresholds)
    oof_probs = np.zeros(len(y_tr), dtype=np.float64)
    skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    for f_tr, f_va in skf.split(X_tr, y_tr):
        m_fold = lgb.LGBMClassifier(
            n_estimators=120,
            max_depth=4,
            num_leaves=15,
            learning_rate=0.05,
            min_child_samples=10,
            monotone_constraints=MONCE_TRI_CONSTRAINTS,
            random_state=42,
            verbose=-1,
        )
        m_fold.fit(X_tr[f_tr], y_tr[f_tr])
        oof_probs[f_va] = m_fold.predict_proba(X_tr[f_va])[:, 1]

    mondrian_thr = fit_mondrian_conformal_thresholds(
        oof_probs, y_tr, bn_tr, alpha=args.conformal_alpha, low_alpha=args.conformal_alpha
    )

    clf_full = lgb.LGBMClassifier(
        n_estimators=120,
        max_depth=4,
        num_leaves=15,
        learning_rate=0.05,
        min_child_samples=10,
        monotone_constraints=MONCE_TRI_CONSTRAINTS,
        random_state=42,
        verbose=-1,
    )
    clf_full.fit(X_tr, y_tr)
    re_monce_probs = clf_full.predict_proba(X_re)[:, 1]
    m_monce_tri = compute_binary_metrics_suite(y_re, re_monce_probs, threshold=0.50)

    triage_decisions = apply_mondrian_3way_triage(re_monce_probs, bn_re, mondrian_thr)
    triage_counts = Counter(triage_decisions)
    n_real = len(y_re)
    auto_rate = (triage_counts["AUTO_FLAG"] + triage_counts["AUTO_APPROVE"]) / max(n_real, 1)

    # Error breakdown by signal name (zero raw text)
    sig_counts: Counter = Counter()
    for r in re_rows:
        for s in r.get("signals", []):
            sig_counts[str(s)] += 1

    script_counts = {
        "bangla": int(np.sum(bn_re == 1)),
        "latin_banglish": int(np.sum(bn_re == 0)),
        "mixed": sum(1 for r in re_rows if str(r.get("language", "")).lower() == "mixed"),
    }
    platforms = sorted({str(r.get("platform_anonymized", "platform_unknown")) for r in re_rows})

    out = {
        "experiment": "AASTHA_H200_Real_Appeals_Frozen_Eval_v2",
        "zero_pii_guarantee": True,
        "hardware": collect_hardware_metadata(),
        "dataset_summary": {
            "n_total": int(n_real),
            "n_positive_flagged": int(np.sum(y_re == 1)),
            "n_clean": int(np.sum(y_re == 0)),
            "script_counts": script_counts,
            "source_platforms_anonymized": platforms,
        },
        "metrics_noisy_or_tau_030": m_noisy_or,
        "metrics_platt_calibrated": m_platt,
        "metrics_monce_tri": m_monce_tri,
        "mondrian_conformal_triage": {
            "thresholds_from_synth_oof": mondrian_thr,
            "decision_counts": {
                "AUTO_FLAG": int(triage_counts["AUTO_FLAG"]),
                "AUTO_APPROVE": int(triage_counts["AUTO_APPROVE"]),
                "HUMAN_REVIEW": int(triage_counts["HUMAN_REVIEW"]),
            },
            "automation_rate": round(auto_rate, 6),
        },
        "script_disparity_noisy_or": compute_script_disparity(
            y_re, (sc_re >= 0.30).astype(np.int64), bn_re, re_rows
        ),
        "script_disparity_monce_tri": compute_script_disparity(
            y_re, (re_monce_probs >= 0.50).astype(np.int64), bn_re, re_rows
        ),
        "error_breakdown": dict(sig_counts.most_common()),
        "pre_registered_criteria_check": {
            "auroc_ge_085": bool((m_monce_tri["auroc"] or 0.0) >= 0.85),
            "zero_pii_verified": True,
        },
    }
    assert_zero_pii_output(out)
    out_path = Path(args.out_real)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"[DONE] Wrote zero-PII real-appeal evaluation to {out_path}")
    return out


def build_arg_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description="Project AASTHA v2: Turnkey H200 / uiu VM Runner (Latency + Real Appeals)"
    )
    ap.add_argument("--mode", choices=["latency", "real_appeals", "all"], required=True)
    # Latency flags
    ap.add_argument("--base_url", default="http://127.0.0.1:8000")
    ap.add_argument("--endpoint", default="/verify")
    ap.add_argument("--warmup_runs", type=int, default=2)
    ap.add_argument("--runs", type=int, default=20)
    ap.add_argument("--docker_container", default="aastha-ml")
    ap.add_argument("--out_latency", default="uiu_latency_benchmark.json")
    # Real appeals flags
    ap.add_argument("--train_synth", default="downloads/eval_v7_predictions.jsonl")
    ap.add_argument("--real_eval", default="data/real_appeals.jsonl")
    ap.add_argument("--conformal_alpha", type=float, default=0.03)
    ap.add_argument("--out_real", default="h200_real_appeals_eval.json")
    return ap


def main() -> None:
    args = build_arg_parser().parse_args()
    if args.mode in ("latency", "all"):
        run_latency_benchmark(args)
    if args.mode in ("real_appeals", "all"):
        run_real_appeals_evaluation(args)


if __name__ == "__main__":
    main()
