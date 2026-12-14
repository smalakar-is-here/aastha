"""Unit tests for v0.3.0 Monotonic Explainability & Counterfactual Recourse.

Verifies:
(a) Exact additive completeness and strict non-negative attribution signs for all
    positive fraud features (plus non-positive verified HMAC benign-link discount).
(b) Accurate top-k risk driver ranking under single- and multi-signal campaigns.
(c) Actionable, structurally monotonic counterfactual recourse for HUMAN_REVIEW and
    AUTO_FLAG campaigns, and empty recourse for AUTO_APPROVE campaigns.
"""
from __future__ import annotations

import numpy as np
import pytest

from aastha_ml.common.schemas import Signal, TriageDecision
from aastha_ml.risk.explainability import (
    BENIGN_DISCOUNT_KEY,
    CounterfactualRecourseGenerator,
    MonotonicAttributionEngine,
)
from aastha_ml.risk.monce_tri import (
    POSITIVE_FEATURES,
    AttestationGuard,
    MonceTriScorer,
    MondrianConformalTriage,
)


# ---------- (a) Attribution sign faithfulness & exact additive completeness ----------
def test_attributions_strictly_non_negative_and_exact_additive_over_random_trials():
    scorer = MonceTriScorer()
    triage = MondrianConformalTriage()
    engine = MonotonicAttributionEngine(scorer=scorer, triage=triage)
    rng = np.random.default_rng(20261214)

    for _ in range(500):
        feats = {k: float(rng.uniform(0.0, 1.0)) for k in POSITIVE_FEATURES}
        benign_str = float(rng.uniform(0.0, 1.0))
        att_valid = bool(rng.integers(0, 2))
        script = "bangla" if rng.integers(0, 2) == 0 else "latin"

        report = engine.explain(
            feats,
            script=script,
            benign_link_strength=benign_str,
            benign_link_attestation_valid=att_valid,
        )

        # Every positive fraud feature must have strictly non-negative attribution
        for feat in POSITIVE_FEATURES:
            attr = report.attributions[feat]
            assert attr >= 0.0, f"Negative attribution {attr} for positive feature {feat}"
            if feats[feat] > 0.0:
                assert attr > 0.0

        # Verified HMAC benign-link discount must be strictly non-positive; unattested must be 0
        if att_valid and benign_str > 0.0:
            assert report.attributions[BENIGN_DISCOUNT_KEY] < 0.0
            assert report.benign_discount_risk < 0.0
            assert not report.sybil_attack_blocked
        else:
            assert BENIGN_DISCOUNT_KEY not in report.attributions
            assert report.benign_discount_risk == 0.0

        # Exact additive completeness: sum of all attributions == risk_score - baseline_score
        total_attr = sum(report.attributions.values())
        assert total_attr == pytest.approx(report.score_delta, abs=1e-12)
        assert report.baseline_score + total_attr == pytest.approx(report.risk_score, abs=1e-12)

        # Alignment with MonceTriScorer.score_features
        expected_risk, expected_level, _, expected_disc = scorer.score_features(
            feats,
            benign_link_strength=benign_str,
            benign_link_attestation_valid=att_valid,
        )
        assert round(report.risk_score, 6) == pytest.approx(expected_risk, abs=1e-6)
        assert report.risk_level == expected_level
        assert round(report.benign_discount_logit, 6) == pytest.approx(expected_disc, abs=1e-6)


def test_attribution_hmac_guard_blocks_forged_and_accepts_valid_attestation():
    guard = AttestationGuard(secret_key="v030-explainability-secret")
    engine = MonotonicAttributionEngine(attestation_guard=guard)
    feats = {"ocr_mismatch_score": 0.45, "hospital_mismatch_score": 0.25}

    valid_payload = guard.sign_benign_link_attestation(
        campaign_id="camp_xai_1",
        linked_campaign_id="inst_hosp_9",
        moderator_id="mod_dhaka_01",
        issued_at="2026-12-14T19:00:00+06:00",
        nonce="n-001",
    )
    forged_payload = valid_payload.model_copy(update={"signature_hex": "0" * 64})

    rep_forged = engine.explain(
        feats,
        benign_link_strength=0.9,
        attestation=forged_payload,
        expected_campaign_id="camp_xai_1",
    )
    assert rep_forged.benign_link_attestation_valid is False
    assert rep_forged.sybil_attack_blocked is True
    assert rep_forged.benign_discount_risk == 0.0
    assert BENIGN_DISCOUNT_KEY not in rep_forged.attributions

    rep_valid = engine.explain(
        feats,
        benign_link_strength=0.9,
        attestation=valid_payload,
        expected_campaign_id="camp_xai_1",
    )
    assert rep_valid.benign_link_attestation_valid is True
    assert rep_valid.sybil_attack_blocked is False
    assert rep_valid.benign_discount_risk < 0.0
    assert rep_valid.risk_score < rep_forged.risk_score
    assert sum(rep_valid.attributions.values()) == pytest.approx(rep_valid.score_delta, abs=1e-12)


def test_attribution_handles_exact_cancellation_and_signal_inputs():
    engine = MonotonicAttributionEngine()
    # Zero features -> zero delta, zero attributions
    rep_zero = engine.explain({})
    assert rep_zero.score_delta == pytest.approx(0.0, abs=1e-12)
    assert all(v == 0.0 for v in rep_zero.attributions.values())
    assert rep_zero.top_k_drivers(3) == []

    # Signal-based attribution wrapper
    sigs = [
        Signal(code="DOCUMENT_REUSED", severity=0.8, message_en="Reused", message_bn="পুনঃব্যবহৃত"),
        Signal(code="OCR_MISMATCH", severity=0.3, message_en="OCR", message_bn="ওসিআর"),
    ]
    rep_sig = engine.explain_signals(sigs, script="latin")
    assert rep_sig.attributions["document_reuse_score"] > rep_sig.attributions["ocr_mismatch_score"] > 0.0
    assert sum(rep_sig.attributions.values()) == pytest.approx(rep_sig.score_delta, abs=1e-12)


# ---------- (b) Top-k driver ranking accuracy ----------
def test_top_k_drivers_ranked_accurately():
    engine = MonotonicAttributionEngine()
    # Weights: document_reuse_score (5.20) > no_evidence_score (4.20) >
    #          hospital_mismatch_score (3.50) > ocr_mismatch_score (2.75) > duplicate_appeal_score (2.10)
    feats = {
        "document_reuse_score": 0.85,
        "no_evidence_score": 0.60,
        "hospital_mismatch_score": 0.50,
        "ocr_mismatch_score": 0.30,
        "duplicate_appeal_score": 0.15,
    }
    report = engine.explain(feats, benign_link_strength=1.0, benign_link_attestation_valid=True)

    top3 = report.top_k_drivers(k=3)
    assert [d.feature for d in top3] == [
        "document_reuse_score",
        "no_evidence_score",
        "hospital_mismatch_score",
    ]
    assert top3[0].risk_contribution > top3[1].risk_contribution > top3[2].risk_contribution > 0.0
    assert all(not d.is_benign_discount for d in top3)

    # Convenience method on engine matches report.top_k_drivers
    top2 = engine.top_k_drivers(feats, k=2)
    assert [d.feature for d in top2] == ["document_reuse_score", "no_evidence_score"]


# ---------- (c) Counterfactual recourse: HUMAN_REVIEW, AUTO_FLAG, AUTO_APPROVE ----------
def test_counterfactual_recourse_empty_for_auto_approve():
    generator = CounterfactualRecourseGenerator()
    clean_feats = {"ocr_mismatch_score": 0.05}

    plan = generator.generate(clean_feats, script="bangla")
    assert plan.current_decision == TriageDecision.AUTO_APPROVE
    assert plan.projected_decision == TriageDecision.AUTO_APPROVE
    assert plan.is_empty
    assert plan.steps == ()
    assert plan.achieved_target is True
    assert plan.projected_risk_score == pytest.approx(plan.current_risk_score, abs=1e-9)


def test_counterfactual_recourse_actionable_for_human_review_and_monotonic():
    generator = CounterfactualRecourseGenerator()
    # Moderate OCR mismatch puts campaign cleanly into HUMAN_REVIEW (0.18 < risk < 0.72)
    review_feats = {"ocr_mismatch_score": 0.65}

    plan = generator.generate(review_feats, script="bangla")
    assert plan.current_decision == TriageDecision.HUMAN_REVIEW
    assert not plan.is_empty
    assert len(plan.steps) == 1
    assert plan.achieved_target is True
    assert plan.projected_decision == TriageDecision.AUTO_APPROVE
    assert plan.projected_risk_score <= plan.target_threshold
    assert plan.projected_risk_score < plan.current_risk_score

    step = plan.steps[0]
    assert step.feature == "ocr_mismatch_score"
    assert 0.0 <= step.target_value < step.current_value
    assert "ocr_mismatch_score" in step.instruction
    assert "hospital-verified discharge summary" in step.instruction.lower()


def test_counterfactual_recourse_actionable_for_auto_flag_and_enforces_monotonicity():
    generator = CounterfactualRecourseGenerator()
    # Severe multi-signal campaign routed to AUTO_FLAG (risk >= 0.72)
    flag_feats = {
        "document_reuse_score": 0.75,
        "ocr_mismatch_score": 0.60,
        "amount_inflation_score": 0.55,
    }

    plan = generator.generate(flag_feats, script="bangla")
    assert plan.current_decision == TriageDecision.AUTO_FLAG
    assert not plan.is_empty
    assert plan.projected_risk_score < plan.current_risk_score
    assert plan.projected_decision == TriageDecision.AUTO_APPROVE
    assert plan.achieved_target is True

    # Structural monotonicity: every positive feature step must strictly decrease the feature
    for step in plan.steps:
        if not step.is_benign_attestation:
            assert 0.0 <= step.target_value < step.current_value
            assert step.estimated_risk_reduction > 0.0
            assert step.instruction.strip() != ""

    # Counterfactual feature vector must never increase any positive fraud feature
    for feat, orig_val in flag_feats.items():
        assert plan.counterfactual_features[feat] <= orig_val


def test_counterfactual_recourse_recommends_hmac_attestation_for_unattested_link():
    generator = CounterfactualRecourseGenerator()
    # Borderline HUMAN_REVIEW with an unattested benign link (blocked by Sybil guard)
    borderline_feats = {"ocr_mismatch_score": 0.48}

    plan = generator.generate(
        borderline_feats,
        script="latin",
        benign_link_strength=1.0,
        benign_link_attestation_valid=False,
    )
    assert plan.current_decision == TriageDecision.HUMAN_REVIEW
    assert not plan.is_empty
    assert plan.requires_hmac_attestation is True
    assert any(
        step.is_benign_attestation and "HMAC-attested" in step.instruction
        for step in plan.steps
    )
    assert plan.projected_risk_score < plan.current_risk_score
    assert plan.achieved_target is True
