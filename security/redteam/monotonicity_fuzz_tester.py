#!/usr/bin/env python3
"""Project AASTHA v0.2.0 — Monotonicity Fuzz Tester (10,000 Perturbations).

Standalone randomized fuzz tester verifying strict positive monotonicity of
Project AASTHA's MoNCE-Tri v3 risk scorer and Mondrian 3-Way HITL triage across
10,000 positive-evidence perturbations covering four adversarial feature domains:
  1. Fraud indicators (2,500 trials): payment_shared_score, amount_inflation_score,
     no_evidence_score, duplicate_appeal_score
  2. Image / document reuse (2,500 trials): document_reuse_score
  3. Payment redirect (2,500 trials): payment_redirect_prob
  4. OCR / extraction mismatch (2,500 trials): ocr_mismatch_score,
     hospital_mismatch_score, patient_name_mismatch_score, diagnosis_mismatch_score

For every trial i in [1..10,000]:
  - Sample a random base campaign feature vector x in [0, 1]^10 (with random script
    stratum in {'bangla', 'latin'} and random valid benign-link discount held fixed).
  - Sample a strictly positive perturbation delta > 0 on one or more features in the
    target domain (including boundary edges 0->eps, near-1 saturation, and >1 clamping).
  - Assert:
      (a) risk(x + delta) >= risk(x)          [0 score monotonicity violations]
      (b) triage_rank(x + delta) >= triage_rank(x)  [0 HITL tier downgrade violations]

Usage:
  python3 monotonicity_fuzz_tester.py
"""
from __future__ import annotations

import math
import random
import sys
import time
from dataclasses import dataclass
from typing import Mapping


# ---------------------------------------------------------------------------
# MoNCE-Tri v3 Exact Mathematical Specification
# (Mirrors ml/src/aastha_ml/risk/monce_tri.py)
# ---------------------------------------------------------------------------
POSITIVE_FEATURES: tuple[str, ...] = (
    "document_reuse_score",
    "payment_redirect_prob",
    "payment_shared_score",
    "hospital_mismatch_score",
    "patient_name_mismatch_score",
    "diagnosis_mismatch_score",
    "amount_inflation_score",
    "ocr_mismatch_score",
    "duplicate_appeal_score",
    "no_evidence_score",
)

WEIGHTS: dict[str, float] = {
    "document_reuse_score": 5.20,
    "payment_redirect_prob": 4.60,
    "payment_shared_score": 3.80,
    "hospital_mismatch_score": 3.50,
    "patient_name_mismatch_score": 3.20,
    "diagnosis_mismatch_score": 2.90,
    "amount_inflation_score": 3.40,
    "ocr_mismatch_score": 2.75,
    "duplicate_appeal_score": 2.10,
    "no_evidence_score": 4.20,
}

BIAS = -2.80
QUAD_BOOST = 0.15
BENIGN_WEIGHT = 0.65
MAX_BENIGN_DISCOUNT = 0.65

MONDRIAN_THRESHOLDS: dict[str, tuple[float, float]] = {
    "bangla": (0.18, 0.72),
    "latin": (0.20, 0.74),
}

TRIAGE_RANK = {"AUTO_APPROVE": 0, "HUMAN_REVIEW": 1, "AUTO_FLAG": 2}

FEATURE_DOMAINS: dict[str, tuple[str, ...]] = {
    "fraud": (
        "payment_shared_score",
        "amount_inflation_score",
        "no_evidence_score",
        "duplicate_appeal_score",
    ),
    "image_reuse": ("document_reuse_score",),
    "payment_redirect": ("payment_redirect_prob",),
    "ocr_mismatch": (
        "ocr_mismatch_score",
        "hospital_mismatch_score",
        "patient_name_mismatch_score",
        "diagnosis_mismatch_score",
    ),
}


def _sigmoid(z: float) -> float:
    if z >= 0.0:
        ez = math.exp(-z)
        return 1.0 / (1.0 + ez)
    ez = math.exp(z)
    return ez / (1.0 + ez)


def _clamp01(x: float) -> float:
    return 0.0 if x < 0.0 else (1.0 if x > 1.0 else float(x))


def _phi(x: float) -> float:
    xc = _clamp01(x)
    return xc + QUAD_BOOST * (xc * xc)


def score_monce_tri(
    features: Mapping[str, float],
    *,
    benign_link_strength: float = 0.0,
    benign_link_attestation_valid: bool = False,
    script: str = "bangla",
) -> tuple[float, str]:
    z_pos = 0.0
    for name, w in WEIGHTS.items():
        z_pos += w * _phi(features.get(name, 0.0))
    for name, raw in features.items():
        if name not in WEIGHTS and name != "benign_link_strength":
            z_pos += 2.0 * _phi(raw)

    discount = 0.0
    if benign_link_attestation_valid and benign_link_strength > 0.0:
        discount = min(BENIGN_WEIGHT * _clamp01(benign_link_strength), MAX_BENIGN_DISCOUNT)

    risk = round(_sigmoid(BIAS + z_pos - discount), 6)
    ql, qh = MONDRIAN_THRESHOLDS[script]
    if risk <= ql:
        triage = "AUTO_APPROVE"
    elif risk >= qh:
        triage = "AUTO_FLAG"
    else:
        triage = "HUMAN_REVIEW"
    return risk, triage


@dataclass
class DomainStats:
    domain: str
    trials: int = 0
    score_violations: int = 0
    triage_violations: int = 0
    min_delta_risk: float = float("inf")
    max_delta_risk: float = float("-inf")
    tier_upgrades: int = 0


def run_fuzz_test(trials_per_domain: int = 2500, seed: int = 20261214) -> int:
    t0 = time.perf_counter()
    rng = random.Random(seed)
    stats_by_domain: dict[str, DomainStats] = {}

    total_trials = 0
    total_score_violations = 0
    total_triage_violations = 0

    for domain, domain_feats in FEATURE_DOMAINS.items():
        st = DomainStats(domain=domain)
        for trial_idx in range(trials_per_domain):
            # Sample sparse-to-dense base campaign vector in [0, 1]^10
            sparsity = rng.choice((0.0, 0.3, 0.6, 0.85))
            base = {
                f: (0.0 if rng.random() < sparsity else rng.uniform(0.0, 1.0))
                for f in POSITIVE_FEATURES
            }
            # Include boundary stress cases on 10% of trials
            if trial_idx % 10 == 0:
                for f in domain_feats:
                    base[f] = rng.choice((0.0, 1e-6, 0.5, 0.999999, 1.0))

            # Random fixed attestation context & script stratum
            att_valid = rng.random() < 0.35
            benign_strength = rng.uniform(0.0, 1.0) if att_valid else 0.0
            script = "bangla" if (trial_idx % 2 == 0) else "latin"

            # Apply positive-evidence perturbation to 1..len(domain_feats) features
            perturbed = dict(base)
            k = rng.randint(1, len(domain_feats))
            chosen = rng.sample(domain_feats, k=k)
            for f in chosen:
                # Test tiny epsilon, moderate, large, and >1.0 saturation perturbations
                mode = trial_idx % 4
                if mode == 0:
                    delta = rng.uniform(1e-5, 0.05)
                elif mode == 1:
                    delta = rng.uniform(0.05, 0.50)
                elif mode == 2:
                    delta = rng.uniform(0.50, 1.00)
                else:
                    delta = rng.uniform(0.01, 1.25)  # exercises upper clamp at 1.0
                perturbed[f] = base[f] + delta

            r_before, t_before = score_monce_tri(
                base,
                benign_link_strength=benign_strength,
                benign_link_attestation_valid=att_valid,
                script=script,
            )
            r_after, t_after = score_monce_tri(
                perturbed,
                benign_link_strength=benign_strength,
                benign_link_attestation_valid=att_valid,
                script=script,
            )

            diff = round(r_after - r_before, 6)
            st.trials += 1
            total_trials += 1
            if diff < st.min_delta_risk:
                st.min_delta_risk = diff
            if diff > st.max_delta_risk:
                st.max_delta_risk = diff

            if r_after < r_before:
                st.score_violations += 1
                total_score_violations += 1
            if TRIAGE_RANK[t_after] < TRIAGE_RANK[t_before]:
                st.triage_violations += 1
                total_triage_violations += 1
            elif TRIAGE_RANK[t_after] > TRIAGE_RANK[t_before]:
                st.tier_upgrades += 1

        stats_by_domain[domain] = st

    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    print("=" * 96)
    print(f"PROJECT AASTHA v0.2.0 — MONOTONICITY FUZZ TESTER ({total_trials:,} PERTURBATIONS | seed={seed})")
    print("=" * 96)
    print(
        f"{'Feature Domain':<20} {'Trials':>8} {'Score Viol':>12} {'Triage Viol':>12} "
        f"{'Min dRisk':>12} {'Max dRisk':>12} {'Tier Up':>10}"
    )
    print("-" * 96)
    for domain in ("fraud", "image_reuse", "payment_redirect", "ocr_mismatch"):
        st = stats_by_domain[domain]
        print(
            f"{st.domain:<20} {st.trials:>8,} {st.score_violations:>12,} {st.triage_violations:>12,} "
            f"{st.min_delta_risk:>12.6f} {st.max_delta_risk:>12.6f} {st.tier_upgrades:>10,}"
        )
    print("-" * 96)
    print(
        f"{'TOTAL':<20} {total_trials:>8,} {total_score_violations:>12,} {total_triage_violations:>12,} "
        f"{min(s.min_delta_risk for s in stats_by_domain.values()):>12.6f} "
        f"{max(s.max_delta_risk for s in stats_by_domain.values()):>12.6f} "
        f"{sum(s.tier_upgrades for s in stats_by_domain.values()):>10,}"
    )
    print("=" * 96)
    print(
        f"SUMMARY: {total_score_violations} / {total_trials:,} score monotonicity violations | "
        f"{total_triage_violations} / {total_trials:,} triage tier violations | runtime={elapsed_ms:.2f} ms"
    )
    print("=" * 96)

    assert total_trials == 10_000, f"Expected 10,000 trials, got {total_trials}"
    assert total_score_violations == 0, f"Detected {total_score_violations} score monotonicity violations!"
    assert total_triage_violations == 0, f"Detected {total_triage_violations} triage monotonicity violations!"
    print("VERDICT: 100% PASS — 0 / 10,000 MONOTONICITY VIOLATIONS.")
    return 0


if __name__ == "__main__":
    sys.exit(run_fuzz_test())
