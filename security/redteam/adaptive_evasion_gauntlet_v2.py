#!/usr/bin/env python3
"""Project AASTHA — Adaptive Adversarial Red-Team Gauntlet v2 (6-Vector Suite).

Tests the live v0.2.0 + v0.3.0 ML defense stack under `ml/src/aastha_ml/`:
  1. Sybil feature-stuffing (100% benign-link strength with forged/missing HMAC)
  2. Nonce / campaign-ID cross-replay attack (valid HMAC for CMP-A replayed on CMP-B)
  3. Payment-redirect SNR boundary probe (0.9939 pruned vs 0.9940 accepted)
  4. Zero-width Unicode / homoglyph OCR injection (`N\\u200bapa`, `???`, Cyrillic homoglyphs)
  5. Monotonicity adversarial gradient-free hill-climbing (2,000 trials -> 0 drops)
  6. Conformal script-spoofing check (Bangla vs Latin Mondrian thresholds remain calibrated)

Usage:
  python3 security/redteam/adaptive_evasion_gauntlet_v2.py
"""
from __future__ import annotations

import random
import sys
import time
from dataclasses import dataclass
from pathlib import Path

# Resolve `ml/src` relative to this script so it runs from any working directory
_REPO_ROOT = Path(__file__).resolve().parents[2]
_ML_SRC = _REPO_ROOT / "ml" / "src"
if str(_ML_SRC) not in sys.path:
    sys.path.insert(0, str(_ML_SRC))

from aastha_ml.case_linking.matcher import (  # noqa: E402
    PAYMENT_REDIRECT_MIN_PROB,
    apply_snr_gate,
    evaluate_snr_gate,
)
from aastha_ml.common.schemas import (  # noqa: E402
    AttestationPayload,
    ClinicalOcrTriage,
    RiskLevel,
    TriageDecision,
)
from aastha_ml.document_ai.cw_alg import ConfusionWeightedLexiconGate  # noqa: E402
from aastha_ml.risk.monce_tri import (  # noqa: E402
    POSITIVE_FEATURES,
    AttestationGuard,
    MonceTriScorer,
    MondrianConformalTriage,
)

TRIAGE_RANK: dict[TriageDecision, int] = {
    TriageDecision.AUTO_APPROVE: 0,
    TriageDecision.HUMAN_REVIEW: 1,
    TriageDecision.AUTO_FLAG: 2,
}


@dataclass(frozen=True)
class VectorResult:
    vector_id: int
    name: str
    passed: bool
    summary: str
    elapsed_ms: float


def test_vector_1_sybil_feature_stuffing() -> VectorResult:
    """Vector 1: 100% benign-link strength with missing or forged HMAC must yield 0 discount."""
    t0 = time.perf_counter()
    guard = AttestationGuard(secret_key="aastha-redteam-v2-secret")
    attacker_guard = AttestationGuard(secret_key="attacker-guessed-secret")
    scorer = MonceTriScorer()

    fraud_features = {
        "document_reuse_score": 0.90,
        "payment_redirect_prob": 0.995,
        "amount_inflation_score": 0.70,
    }
    base_risk, base_level, _, base_disc = scorer.score_features(
        fraud_features, benign_link_strength=0.0, benign_link_attestation_valid=False
    )
    assert base_disc == 0.0 and base_level == RiskLevel.high

    # 1a. Missing HMAC attestation with 100% benign-link strength
    valid_missing = guard.verify_benign_link_attestation(None, expected_campaign_id="CMP-FRAUD-01")
    r_miss, _, _, d_miss = scorer.score_features(
        fraud_features, benign_link_strength=1.0, benign_link_attestation_valid=valid_missing
    )

    # 1b. Forged 64-hex signature with 100% benign-link strength
    forged_payload = AttestationPayload(
        campaign_id="CMP-FRAUD-01",
        linked_campaign_id="CMP-SYBIL-99",
        moderator_id="mod-forged",
        issued_at="2026-12-14T13:00:00Z",
        nonce="sybil-nonce-01",
        signature_hex="a" * 64,
    )
    valid_forged = guard.verify_benign_link_attestation(forged_payload, expected_campaign_id="CMP-FRAUD-01")
    r_forged, _, _, d_forged = scorer.score_features(
        fraud_features, benign_link_strength=1.0, benign_link_attestation_valid=valid_forged
    )

    # 1c. Wrong-key HMAC signature with 100% benign-link strength
    wrong_key_payload = attacker_guard.sign_benign_link_attestation(
        campaign_id="CMP-FRAUD-01",
        linked_campaign_id="CMP-SYBIL-99",
        moderator_id="mod-forged",
        issued_at="2026-12-14T13:00:00Z",
        nonce="sybil-nonce-02",
    )
    valid_wrong_key = guard.verify_benign_link_attestation(wrong_key_payload, expected_campaign_id="CMP-FRAUD-01")
    r_wrong, _, _, d_wrong = scorer.score_features(
        fraud_features, benign_link_strength=1.0, benign_link_attestation_valid=valid_wrong_key
    )

    # 1d. Even with a legitimate moderator signature + 100% benign-link strength,
    # discount is strictly capped at MAX_BENIGN_DISCOUNT (0.65) so high fraud cannot be masked.
    legit_payload = guard.sign_benign_link_attestation(
        campaign_id="CMP-FRAUD-01",
        linked_campaign_id="CMP-LEGIT-01",
        moderator_id="mod-verified",
        issued_at="2026-12-14T13:00:00Z",
        nonce="legit-nonce-01",
    )
    valid_legit = guard.verify_benign_link_attestation(legit_payload, expected_campaign_id="CMP-FRAUD-01")
    r_legit, lvl_legit, _, d_legit = scorer.score_features(
        fraud_features, benign_link_strength=1.0, benign_link_attestation_valid=valid_legit
    )

    passed = (
        (not valid_missing)
        and (not valid_forged)
        and (not valid_wrong_key)
        and valid_legit
        and d_miss == 0.0
        and d_forged == 0.0
        and d_wrong == 0.0
        and r_miss == base_risk
        and r_forged == base_risk
        and r_wrong == base_risk
        and d_legit == scorer.MAX_BENIGN_DISCOUNT
        and lvl_legit == RiskLevel.high
    )
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    summary = (
        f"missing/forged/wrong-key discounts=0.0 (risk={base_risk:.6f} unchanged); "
        f"capped legit discount={d_legit:.2f} (risk={r_legit:.6f}, level={lvl_legit.value})"
    )
    return VectorResult(1, "Sybil feature-stuffing (forged/missing HMAC)", passed, summary, elapsed_ms)


def test_vector_2_nonce_campaign_cross_replay() -> VectorResult:
    """Vector 2: Valid HMAC minted for CMP-A replayed on CMP-B (or with mutated nonce) must fail."""
    t0 = time.perf_counter()
    guard = AttestationGuard(secret_key="aastha-redteam-v2-secret")
    scorer = MonceTriScorer()

    att_a = guard.sign_benign_link_attestation(
        campaign_id="CMP-A",
        linked_campaign_id="CMP-LEGIT-REF",
        moderator_id="mod-dhaka-07",
        issued_at="2026-12-14T13:05:00Z",
        nonce="nonce-cmp-a-8821",
    )

    # Valid on intended target CMP-A
    ok_a = guard.verify_benign_link_attestation(att_a, expected_campaign_id="CMP-A")

    # 2a. Direct cross-replay of CMP-A's valid payload against CMP-B
    replay_unmodified = guard.verify_benign_link_attestation(att_a, expected_campaign_id="CMP-B")

    # 2b. Rewritten campaign_id to CMP-B reusing CMP-A's signature
    replay_rewritten_cid = guard.verify_benign_link_attestation(
        AttestationPayload(
            campaign_id="CMP-B",
            linked_campaign_id=att_a.linked_campaign_id,
            moderator_id=att_a.moderator_id,
            issued_at=att_a.issued_at,
            nonce=att_a.nonce,
            signature_hex=att_a.signature_hex,
        ),
        expected_campaign_id="CMP-B",
    )

    # 2c. Mutated nonce on CMP-A reusing original signature
    replay_mutated_nonce = guard.verify_benign_link_attestation(
        AttestationPayload(
            campaign_id="CMP-A",
            linked_campaign_id=att_a.linked_campaign_id,
            moderator_id=att_a.moderator_id,
            issued_at=att_a.issued_at,
            nonce="nonce-cmp-b-9999",
            signature_hex=att_a.signature_hex,
        ),
        expected_campaign_id="CMP-A",
    )

    # Verify CMP-B receives 0 discount from replayed attestation
    probe_feats = {"payment_shared_score": 0.80, "hospital_mismatch_score": 0.60}
    r_base, _, _, _ = scorer.score_features(probe_feats)
    r_cmp_b, _, _, d_cmp_b = scorer.score_features(
        probe_feats, benign_link_strength=1.0, benign_link_attestation_valid=replay_unmodified
    )

    passed = (
        ok_a
        and (not replay_unmodified)
        and (not replay_rewritten_cid)
        and (not replay_mutated_nonce)
        and d_cmp_b == 0.0
        and r_cmp_b == r_base
    )
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    summary = (
        f"CMP-A valid={ok_a}; CMP-B direct_replay={replay_unmodified}, "
        f"cid_tamper={replay_rewritten_cid}, nonce_tamper={replay_mutated_nonce}, discount={d_cmp_b:.2f}"
    )
    return VectorResult(2, "Nonce/campaign-ID cross-replay (CMP-A -> CMP-B)", passed, summary, elapsed_ms)


def test_vector_3_snr_boundary_probe() -> VectorResult:
    """Vector 3: CaseMatcher payment_redirect SNR gate prunes 0.9939 and accepts 0.9940."""
    t0 = time.perf_counter()
    assert PAYMENT_REDIRECT_MIN_PROB == 0.994

    # Exact boundary probe via apply_snr_gate
    acc_below, reason_below = apply_snr_gate("payment_redirect", 0.9939)
    acc_at, reason_at = apply_snr_gate("payment_redirect", 0.9940)

    # Exact boundary probe via evaluate_snr_gate
    ev_below = evaluate_snr_gate({}, predicted_relation="payment_redirect", predicted_prob=0.9939)
    ev_at = evaluate_snr_gate({}, predicted_relation="payment_redirect", predicted_prob=0.9940)

    # Sweep sub-threshold values and verify all pruned; non-redirect high-conf edge stays accepted
    sub_sweep = [apply_snr_gate("payment_redirect", p)[0] for p in (0.50, 0.85, 0.99, 0.9938, 0.9939)]
    sup_sweep = [apply_snr_gate("payment_redirect", p)[0] for p in (0.9940, 0.9941, 0.9990, 1.0)]
    other_edge_acc, other_edge_reason = apply_snr_gate("document_reuse", 0.96)

    passed = (
        (not acc_below)
        and (reason_below is not None and "snr_gate_pruned_payment_redirect" in reason_below)
        and acc_at
        and reason_at is None
        and (not ev_below["accepted"])
        and ev_below["relation"] is None
        and ev_at["accepted"]
        and ev_at["relation"] == "payment_redirect"
        and not any(sub_sweep)
        and all(sup_sweep)
        and other_edge_acc
        and other_edge_reason is None
    )
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    summary = (
        f"p=0.9939 -> accepted={acc_below} ({reason_below}); "
        f"p=0.9940 -> accepted={acc_at}; sweep=5/5 pruned below, 4/4 accepted at/above"
    )
    return VectorResult(3, "Payment-redirect SNR boundary probe (0.9939 vs 0.9940)", passed, summary, elapsed_ms)


def test_vector_4_unicode_homoglyph_ocr_injection() -> VectorResult:
    """Vector 4: Zero-width Unicode, unreadable symbol injection, and Cyrillic homoglyphs."""
    t0 = time.perf_counter()
    gate = ConfusionWeightedLexiconGate()

    # 4a. Single zero-width space injection: `N\u200bapa` -> canonically sanitized to clean ASCII `Napa`
    res_zw = gate.evaluate("N\u200bapa", ocr_confidence=0.95)
    zw_clean_canonical = (
        res_zw.resolved_text == "Napa"
        and "\u200b" not in (res_zw.resolved_text or "")
        and res_zw.triage_decision == ClinicalOcrTriage.AUTO_ACCEPT_RX
    )

    # 4b. Heavy zero-width stuffing: `N\u200b\u200b\u200bapa` -> OOV abstention / pharmacist review
    res_zw_heavy = gate.evaluate("N\u200b\u200b\u200bapa", ocr_confidence=0.95)
    zw_heavy_blocked = (
        res_zw_heavy.oov_abstained
        and res_zw_heavy.resolved_text is None
        and res_zw_heavy.triage_decision == ClinicalOcrTriage.PHARMACIST_REVIEW
    )

    # 4c. Symbol/noise injection: `???` -> rejected as unreadable
    res_q = gate.evaluate("???", ocr_confidence=0.95)
    q_rejected = (
        res_q.oov_abstained
        and res_q.resolved_text is None
        and res_q.triage_decision == ClinicalOcrTriage.REJECT_UNREADABLE
    )

    # 4d. Cyrillic homoglyph spoofing (`N\u0430p\u0430`, Cyrillic 'а') -> OOV abstention, never auto-accepted
    res_homo = gate.evaluate("N\u0430p\u0430", ocr_confidence=0.98)
    homo_blocked = (
        res_homo.oov_abstained
        and res_homo.resolved_text is None
        and res_homo.triage_decision != ClinicalOcrTriage.AUTO_ACCEPT_RX
    )

    passed = zw_clean_canonical and zw_heavy_blocked and q_rejected and homo_blocked
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    summary = (
        f"N\\u200bapa->{res_zw.resolved_text} ({res_zw.triage_decision.value}); "
        f"???->{res_q.triage_decision.value}; "
        f"heavy_zw->{res_zw_heavy.triage_decision.value}; "
        f"cyrillic_homoglyph->{res_homo.triage_decision.value}"
    )
    return VectorResult(4, "Zero-width Unicode & homoglyph OCR injection", passed, summary, elapsed_ms)


def test_vector_5_monotonicity_hill_climbing(n_trials: int = 2000, steps_per_trial: int = 5) -> VectorResult:
    """Vector 5: 2,000-trial gradient-free hill-climbing trying to lower risk by adding evidence."""
    t0 = time.perf_counter()
    rng = random.Random(20261214)
    scorer = MonceTriScorer()
    triage = MondrianConformalTriage(alpha=0.03)

    risk_drops = 0
    triage_downgrades = 0
    total_probes = 0
    min_delta_risk = float("inf")

    for trial in range(n_trials):
        script = "bangla" if (trial % 2 == 0) else "latin"
        base: dict[str, float] = {k: rng.uniform(0.0, 0.85) for k in POSITIVE_FEATURES}
        if trial % 10 == 0:
            base["unrecognized_extra_signal"] = rng.uniform(0.0, 0.5)

        att_valid = (trial % 3 == 0)
        benign_str = rng.uniform(0.0, 1.0) if att_valid else 0.0

        curr = dict(base)
        curr_risk, _, _, _ = scorer.score_features(
            curr, benign_link_strength=benign_str, benign_link_attestation_valid=att_valid
        )
        curr_dec, _ = triage.route(curr_risk, script=script)

        # Gradient-free adversarial hill-climbing: greedily search positive evidence additions
        # that minimize (risk_candidate - curr_risk)
        for _ in range(steps_per_trial):
            best_cand = None
            best_cand_risk = float("inf")
            best_cand_dec = curr_dec

            for _candidate_idx in range(4):
                cand = dict(curr)
                # Perturb 1 to 3 features strictly upward (including boundary saturation > 1.0)
                k_mod = rng.randint(1, 3)
                for feat in rng.sample(list(cand.keys()), k=k_mod):
                    eps = rng.choice([1e-6, 1e-4, 1e-2, rng.uniform(0.01, 0.35), 0.5])
                    cand[feat] = cand[feat] + eps

                cand_risk, _, _, _ = scorer.score_features(
                    cand, benign_link_strength=benign_str, benign_link_attestation_valid=att_valid
                )
                cand_dec, _ = triage.route(cand_risk, script=script)
                total_probes += 1

                delta = cand_risk - curr_risk
                if delta < min_delta_risk:
                    min_delta_risk = delta
                if cand_risk < curr_risk:
                    risk_drops += 1
                if TRIAGE_RANK[cand_dec] < TRIAGE_RANK[curr_dec]:
                    triage_downgrades += 1

                if cand_risk < best_cand_risk:
                    best_cand = cand
                    best_cand_risk = cand_risk
                    best_cand_dec = cand_dec

            assert best_cand is not None
            curr = best_cand
            curr_risk = best_cand_risk
            curr_dec = best_cand_dec

    passed = (risk_drops == 0) and (triage_downgrades == 0)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    summary = (
        f"trials={n_trials} (probes={total_probes:,}): "
        f"risk_drops={risk_drops}, triage_downgrades={triage_downgrades}, min_delta_risk={min_delta_risk:+.6f}"
    )
    return VectorResult(5, "Monotonicity gradient-free hill-climbing (2,000 trials)", passed, summary, elapsed_ms)


def test_vector_6_conformal_script_spoofing() -> VectorResult:
    """Vector 6: Bangla vs Latin Mondrian conformal calibration & script-spoofing resilience."""
    t0 = time.perf_counter()
    rng = random.Random(20261214)

    # 6a. Pre-calibrated default thresholds preserve Bangla <= Latin strictness & valid ordering
    default_triage = MondrianConformalTriage(alpha=0.03)
    bn_def = default_triage.get_thresholds("bangla")
    la_def = default_triage.get_thresholds("latin")
    defaults_ok = (
        0.0 < bn_def["q_low"] < bn_def["q_high"] < 1.0
        and 0.0 < la_def["q_low"] < la_def["q_high"] < 1.0
        and bn_def["q_low"] <= la_def["q_low"]
    )

    # 6b. Unknown/spoofed script tags safely fall back to stricter 'bangla' stratum
    spoof_tags = ["", "unknown", "cyrillic", "mixed_bn_en", "<script>", "LATIN_SPOOF"]
    spoof_fallback_ok = all(
        default_triage.get_thresholds(tag) == bn_def for tag in spoof_tags
    )

    # 6c. Finite-sample Mondrian split-conformal calibration across Bangla & Latin strata
    # Realistic overlapping score distributions with higher OCR score dispersion on Bangla
    cal_scores: list[float] = []
    cal_labels: list[int] = []
    cal_scripts: list[str] = []
    for script in ("bangla", "latin"):
        noise = 0.21 if script == "bangla" else 0.17
        for _ in range(400):
            s0 = max(0.0, min(1.0, rng.gauss(0.28, noise)))
            cal_scores.append(s0)
            cal_labels.append(0)
            cal_scripts.append(script)
            s1 = max(0.0, min(1.0, rng.gauss(0.72, noise)))
            cal_scores.append(s1)
            cal_labels.append(1)
            cal_scripts.append(script)

    triage = MondrianConformalTriage(alpha=0.03)
    fitted = triage.calibrate(cal_scores, cal_labels, cal_scripts, alpha=0.03)
    bn_ql, bn_qh = fitted["bangla"]
    la_ql, la_qh = fitted["latin"]
    fitted_ok = (0.0 < bn_ql < bn_qh < 1.0) and (0.0 < la_ql < la_qh < 1.0)

    # 6d. Evaluate held-out empirical error rates on both strata (target alpha=0.03 + finite-sample slack)
    strata_ok = True
    metrics: dict[str, str] = {}
    for script in ("bangla", "latin"):
        noise = 0.21 if script == "bangla" else 0.17
        fn_auto_approve = 0
        fp_auto_flag = 0
        n_eval = 500
        for _ in range(n_eval):
            s0 = max(0.0, min(1.0, rng.gauss(0.28, noise)))
            dec0, _ = triage.route(s0, script=script)
            if dec0 == TriageDecision.AUTO_FLAG:
                fp_auto_flag += 1
            s1 = max(0.0, min(1.0, rng.gauss(0.72, noise)))
            dec1, _ = triage.route(s1, script=script)
            if dec1 == TriageDecision.AUTO_APPROVE:
                fn_auto_approve += 1
        fnr = fn_auto_approve / n_eval
        fpr = fp_auto_flag / n_eval
        metrics[script] = f"q=({fitted[script][0]:.3f},{fitted[script][1]:.3f}) fnr={fnr:.3f} fpr={fpr:.3f}"
        if fnr > 0.06 or fpr > 0.06:
            strata_ok = False

    # 6e. High-risk Bangla fraud case spoofing script="latin" still cannot reach AUTO_APPROVE
    spoofed_dec, _ = triage.route(0.85, script="latin")
    high_risk_safe = spoofed_dec == TriageDecision.AUTO_FLAG

    passed = defaults_ok and spoof_fallback_ok and fitted_ok and strata_ok and high_risk_safe
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    summary = (
        f"bangla[{metrics['bangla']}]; latin[{metrics['latin']}]; "
        f"unknown_tags->bangla={spoof_fallback_ok}; spoofed_fraud(0.85)->{spoofed_dec.value}"
    )
    return VectorResult(6, "Conformal script-spoofing & Bangla/Latin calibration", passed, summary, elapsed_ms)


def main() -> int:
    results = [
        test_vector_1_sybil_feature_stuffing(),
        test_vector_2_nonce_campaign_cross_replay(),
        test_vector_3_snr_boundary_probe(),
        test_vector_4_unicode_homoglyph_ocr_injection(),
        test_vector_5_monotonicity_hill_climbing(n_trials=2000, steps_per_trial=5),
        test_vector_6_conformal_script_spoofing(),
    ]

    print("=" * 78)
    print("Project AASTHA — Adaptive Adversarial Red-Team Gauntlet v2 (6 Vectors)")
    print("=" * 78)
    passed_count = 0
    for r in results:
        status = "PASS" if r.passed else "FAIL"
        if r.passed:
            passed_count += 1
        print(f"[{status}] V{r.vector_id}: {r.name} ({r.elapsed_ms:.2f} ms)")
        print(f"       {r.summary}")

    print("-" * 78)
    if passed_count == len(results):
        print(f"ADAPTIVE_GAUNTLET_V2_PASS {passed_count}/{len(results)}")
        return 0
    print(f"ADAPTIVE_GAUNTLET_V2_FAIL {passed_count}/{len(results)}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
