"""Comprehensive v0.2.0 SOTA Engine test suite for Project AASTHA ML service.

Covers:
(a) Strict positive monotonicity over 5,000 randomized perturbations (0 violations).
(b) Sybil fake-benign-link attack defense via HMAC-SHA256 AttestationGuard.
(c) Mondrian script-stratified (Bangla vs. Latin) 3-way HITL conformal triage (alpha=3%).
(d) CW-ALG v3 confusion-weighted correction, OOV abstention, dynamic lexicon, 3-way clinical triage.
(e) Matcher SNR gate (`payment_redirect >= 0.994`) and `single_t20` fast mode.
(f) FastAPI TestClient end-to-end tests for all `/v2/*` and backwards-compatible `/v1/*` endpoints.
"""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from aastha_ml import __version__
from aastha_ml.api.app import app, attestation_guard
from aastha_ml.case_linking.matcher import (
    FAST_MODE_TREES,
    PAYMENT_REDIRECT_MIN_PROB,
    apply_snr_gate,
    evaluate_snr_gate,
)
from aastha_ml.common.schemas import (
    ClinicalOcrTriage,
    RiskLevel,
    Signal,
    TriageDecision,
)
from aastha_ml.document_ai.cw_alg import (
    BD_ESSENTIAL_MEDICINES,
    ConfusionWeightedLexiconGate,
    confusion_weighted_distance,
)
from aastha_ml.risk.monce_tri import (
    POSITIVE_FEATURES,
    AttestationGuard,
    MonceTriScorer,
    MondrianConformalTriage,
)
from aastha_ml.risk.scorer import score as legacy_score


# ---------- (a) Strict Monotonicity (5,000 randomized perturbations) ----------
def test_monce_tri_strict_monotonicity_5000_perturbations():
    scorer = MonceTriScorer()
    rng = np.random.default_rng(20261214)
    violations = 0

    for _ in range(5000):
        base = {k: float(rng.uniform(0.0, 0.85)) for k in POSITIVE_FEATURES}
        benign_str = float(rng.uniform(0.0, 1.0))
        att_valid = bool(rng.integers(0, 2))

        base_risk, _, _, _ = scorer.score_features(
            base,
            benign_link_strength=benign_str,
            benign_link_attestation_valid=att_valid,
        )

        # Perturb 1..4 positive-evidence features strictly upward
        perturbed = dict(base)
        n_bump = int(rng.integers(1, 5))
        chosen = rng.choice(POSITIVE_FEATURES, size=n_bump, replace=False)
        for feat in chosen:
            delta = float(rng.uniform(1e-4, 0.5))
            perturbed[str(feat)] = min(1.0, perturbed[str(feat)] + delta)

        new_risk, _, _, _ = scorer.score_features(
            perturbed,
            benign_link_strength=benign_str,
            benign_link_attestation_valid=att_valid,
        )
        if new_risk < base_risk:
            violations += 1

    assert violations == 0, f"Detected {violations} monotonicity violations out of 5,000 perturbations"


def test_monce_tri_rejects_negative_weights_and_caps_benign_discount():
    with pytest.raises(ValueError):
        MonceTriScorer(weights={"document_reuse_score": -0.5})

    scorer = MonceTriScorer()
    strong_fraud = {"document_reuse_score": 0.95, "payment_redirect_prob": 0.996}
    risk_no_disc, _, _, d0 = scorer.score_features(
        strong_fraud, benign_link_strength=1.0, benign_link_attestation_valid=False
    )
    risk_with_disc, level_with_disc, _, d1 = scorer.score_features(
        strong_fraud, benign_link_strength=1.0, benign_link_attestation_valid=True
    )
    assert d0 == 0.0
    assert 0.0 < d1 <= scorer.max_benign_discount
    assert risk_with_disc < risk_no_disc
    # Capped discount cannot hide severe multi-signal fraud
    assert level_with_disc == RiskLevel.high


def test_scorer_backwards_compatibility_v010_and_v020():
    sigs = [
        Signal(code="HOSPITAL_MISMATCH", severity=0.7, message_en="Mismatch", message_bn="অমিল"),
        Signal(code="AMOUNT_EXCEEDS_EVIDENCE", severity=0.5, message_en="High amount", message_bn="বেশি টাকা"),
    ]
    r_v2, lvl_v2 = legacy_score(sigs)  # default engine="monce_tri_v3"
    r_v1, lvl_v1 = legacy_score(sigs, engine="noisy_or_v0")
    assert 0.0 <= r_v2 <= 1.0 and lvl_v2 in (RiskLevel.review, RiskLevel.high)
    assert r_v1 == 0.85 and lvl_v1 == RiskLevel.high

    clean_r, clean_lvl = legacy_score([])
    assert clean_lvl == RiskLevel.low and clean_r < 0.2


# ---------- (b) Sybil Fake-Benign-Link Defense (HMAC-SHA256) ----------
def test_sybil_benign_link_blocked_when_missing_or_forged_and_allowed_when_valid():
    guard = AttestationGuard(secret_key="unit-test-secret-key")
    scorer = MonceTriScorer()
    borderline = {"hospital_mismatch_score": 0.55}

    # 1. Missing attestation -> Sybil blocked, zero discount
    assert guard.verify_benign_link_attestation(None, expected_campaign_id="camp_42") is False
    r_base, _, _, d_none = scorer.score_features(
        borderline, benign_link_strength=1.0, benign_link_attestation_valid=False
    )
    assert d_none == 0.0

    # 2. Forged signature -> Sybil blocked
    forged = {
        "campaign_id": "camp_42",
        "linked_campaign_id": "camp_01",
        "moderator_id": "mod_sybil",
        "issued_at": "2026-12-14T12:00:00Z",
        "signature_hex": "a" * 64,
    }
    assert guard.verify_benign_link_attestation(forged, expected_campaign_id="camp_42") is False

    # 3. Valid signature, but replayed onto a different campaign_id -> blocked
    valid_att = guard.sign_benign_link_attestation(
        campaign_id="camp_42",
        linked_campaign_id="camp_01",
        moderator_id="mod_dhaka_07",
        issued_at="2026-12-14T12:00:00Z",
        nonce="n-991",
    )
    assert guard.verify_benign_link_attestation(valid_att, expected_campaign_id="camp_99") is False

    # 4. Valid signature for exact campaign -> verified and benign discount applied
    assert guard.verify_benign_link_attestation(valid_att, expected_campaign_id="camp_42") is True
    r_valid, _, _, d_valid = scorer.score_features(
        borderline, benign_link_strength=1.0, benign_link_attestation_valid=True
    )
    assert d_valid > 0.0
    assert r_valid < r_base


# ---------- (c) Mondrian Script-Stratified 3-Way Conformal Triage ----------
def test_mondrian_conformal_triage_bangla_and_latin():
    triage = MondrianConformalTriage(alpha=0.03)
    for script in ("bangla", "latin"):
        d_low, th = triage.route(0.05, script=script)
        d_mid, _ = triage.route(0.45, script=script)
        d_high, _ = triage.route(0.90, script=script)
        assert d_low == TriageDecision.AUTO_APPROVE
        assert d_mid == TriageDecision.HUMAN_REVIEW
        assert d_high == TriageDecision.AUTO_FLAG
        assert th["q_low"] < th["q_high"]

    # Verify finite-sample calibration across both scripts
    rng = np.random.default_rng(42)
    scores = np.concatenate([rng.uniform(0.02, 0.25, 100), rng.uniform(0.70, 0.98, 100)])
    labels = np.array([0] * 100 + [1] * 100)
    scripts = ["bangla"] * 50 + ["latin"] * 50 + ["bangla"] * 50 + ["latin"] * 50
    fitted = triage.calibrate(scores, labels, scripts, alpha=0.03)
    assert fitted["bangla"][0] <= fitted["bangla"][1]
    assert fitted["latin"][0] <= fitted["latin"][1]


# ---------- (d) CW-ALG v3 Lexicon Gate, OOV Abstention & Clinical OCR Triage ----------
def test_cw_alg_confusion_correction_oov_abstention_and_3way_triage():
    gate = ConfusionWeightedLexiconGate()
    assert "Napa" in BD_ESSENTIAL_MEDICINES and "Seclo" in BD_ESSENTIAL_MEDICINES

    # Visually confusable glyph ('0' vs 'o') costs less than non-confusable ('z' vs 'o')
    assert confusion_weighted_distance("Secl0", "Seclo") < confusion_weighted_distance("Seclz", "Seclo")

    # 1. Exact/near-exact confusion correction -> AUTO_ACCEPT_RX
    res_accept = gate.evaluate("Secl0", ocr_confidence=0.92)
    assert res_accept.resolved_text == "Seclo"
    assert res_accept.generic_name == "Omeprazole"
    assert res_accept.oov_abstained is False
    assert res_accept.triage_decision == ClinicalOcrTriage.AUTO_ACCEPT_RX

    # 2. Multi-word essential brand
    res_extra = gate.evaluate("Napa Extr0", ocr_confidence=0.90)
    assert res_extra.resolved_text == "Napa Extra"
    assert res_extra.triage_decision == ClinicalOcrTriage.AUTO_ACCEPT_RX

    # 3. OOV brand -> abstains instead of hallucinating a wrong brand -> PHARMACIST_REVIEW
    res_oov = gate.evaluate("ZyrtecPlus", ocr_confidence=0.82)
    assert res_oov.oov_abstained is True
    assert res_oov.resolved_text is None
    assert res_oov.triage_decision == ClinicalOcrTriage.PHARMACIST_REVIEW

    # 4. Unreadable garbage / very low confidence -> REJECT_UNREADABLE
    res_reject = gate.evaluate("???##", ocr_confidence=0.12)
    assert res_reject.triage_decision == ClinicalOcrTriage.REJECT_UNREADABLE
    assert res_reject.resolved_text is None

    # 5. Dynamic offline lexicon loading from JSON file
    with tempfile.TemporaryDirectory() as tmp:
        lex_path = Path(tmp) / "custom_lex.json"
        lex_path.write_text(json.dumps({"ZyrtecPlus": "Cetirizine Plus"}), encoding="utf-8")
        gate.load_lexicon(lex_path)
    res_after_load = gate.evaluate("ZyrtecPlus", ocr_confidence=0.95)
    assert res_after_load.oov_abstained is False
    assert res_after_load.resolved_text == "ZyrtecPlus"
    assert res_after_load.generic_name == "Cetirizine Plus"
    assert res_after_load.triage_decision == ClinicalOcrTriage.AUTO_ACCEPT_RX


# ---------- (e) Matcher SNR Gate (payment_redirect >= 0.994) & fast_mode ----------
def test_matcher_snr_gate_payment_redirect_threshold():
    assert PAYMENT_REDIRECT_MIN_PROB == 0.994
    assert FAST_MODE_TREES == 20

    # Clean FP payment_redirect edges below 0.994 are pruned
    ok_low, reason_low = apply_snr_gate("payment_redirect", 0.950)
    ok_edge, reason_edge = apply_snr_gate("payment_redirect", 0.9939)
    assert ok_low is False and reason_low is not None and "snr_gate_pruned" in reason_low
    assert ok_edge is False and reason_edge is not None and "snr_gate_pruned" in reason_edge

    # High-SNR payment_redirect edges >= 0.994 are accepted
    ok_pass, reason_pass = apply_snr_gate("payment_redirect", 0.994)
    ok_high, _ = apply_snr_gate("payment_redirect", 0.998)
    assert ok_pass is True and reason_pass is None
    assert ok_high is True

    # Other relations still use standard min_prob=0.5
    ok_doc, _ = apply_snr_gate("document_reuse", 0.85)
    assert ok_doc is True

    # evaluate_snr_gate with fast_mode="single_t20"
    pruned = evaluate_snr_gate(
        {"name_sim": 0.80, "both_have_payment": 1.0, "same_payment": 0.0},
        predicted_relation="payment_redirect",
        predicted_prob=0.985,
        fast_mode="single_t20",
    )
    assert pruned["accepted"] is False
    assert pruned["relation"] is None
    assert pruned["fast_mode"] == "single_t20"

    accepted = evaluate_snr_gate(
        {"name_sim": 0.95, "both_have_payment": 1.0, "same_payment": 0.0, "doc_reused": 1.0},
        predicted_relation="payment_redirect",
        predicted_prob=0.996,
        fast_mode="single_t20",
    )
    assert accepted["accepted"] is True
    assert accepted["relation"] == "payment_redirect"


# ---------- (f) FastAPI TestClient End-to-End Tests (/v2/* and /v1/*) ----------
def test_fastapi_v2_and_v1_endpoints():
    assert __version__ == "0.6.0"
    assert app.version == __version__
    client = TestClient(app)

    # v0.1.0 backwards-compatible health & models
    r_health = client.get("/health")
    assert r_health.status_code == 200 and r_health.json()["status"] == "ok"
    r_models = client.get("/v1/models")
    assert r_models.status_code == 200 and r_models.json()["pipeline"] == __version__

    # GET /v2/health/sota
    r_sota = client.get("/v2/health/sota")
    assert r_sota.status_code == 200
    sota_body = r_sota.json()
    assert sota_body["service_version"] == __version__
    assert sota_body["benchmarks"]["monce_tri_v3"]["monotonicity_violations"] == 0
    assert sota_body["benchmarks"]["case_linking_snr_gate"]["payment_redirect_min_prob"] == 0.994

    # POST /v2/triage/monce-tri (forged Sybil attack blocked)
    r_sybil = client.post(
        "/v2/triage/monce-tri",
        json={
            "campaign_id": "c_sybil_1",
            "script": "bangla",
            "hospital_mismatch_score": 0.6,
            "benign_link_strength": 1.0,
            "attestation": {
                "campaign_id": "c_sybil_1",
                "linked_campaign_id": "c_legit_0",
                "moderator_id": "fake_mod",
                "issued_at": "2026-12-14T10:00:00Z",
                "signature_hex": "0" * 64,
            },
        },
    )
    assert r_sybil.status_code == 200
    b_sybil = r_sybil.json()
    assert b_sybil["benign_link_attestation_valid"] is False
    assert b_sybil["sybil_attack_blocked"] is True
    assert b_sybil["benign_discount_applied"] == 0.0

    # POST /v2/triage/monce-tri (valid HMAC attestation accepted)
    valid_att = attestation_guard.sign_benign_link_attestation(
        campaign_id="c_sybil_1",
        linked_campaign_id="c_legit_0",
        moderator_id="mod_uiu_01",
        issued_at="2026-12-14T10:00:00Z",
    )
    r_valid = client.post(
        "/v2/triage/monce-tri",
        json={
            "campaign_id": "c_sybil_1",
            "script": "latin",
            "hospital_mismatch_score": 0.6,
            "benign_link_strength": 1.0,
            "attestation": valid_att.model_dump(),
        },
    )
    assert r_valid.status_code == 200
    b_valid = r_valid.json()
    assert b_valid["benign_link_attestation_valid"] is True
    assert b_valid["sybil_attack_blocked"] is False
    assert b_valid["benign_discount_applied"] > 0.0
    assert b_valid["risk_score"] < b_sybil["risk_score"]

    # POST /v2/handwriting/cw-alg
    r_cw = client.post(
        "/v2/handwriting/cw-alg",
        json={"raw_text": "Secl0", "ocr_confidence": 0.91},
    )
    assert r_cw.status_code == 200
    b_cw = r_cw.json()
    assert b_cw["resolved_text"] == "Seclo"
    assert b_cw["triage_decision"] == "AUTO_ACCEPT_RX"

    # POST /v2/case-linking/snr-gate (pruned vs accepted)
    r_snr_prune = client.post(
        "/v2/case-linking/snr-gate",
        json={
            "pair_features": {"name_sim": 0.8, "both_have_payment": 1.0, "same_payment": 0.0},
            "predicted_relation": "payment_redirect",
            "predicted_prob": 0.97,
            "fast_mode": "single_t20",
        },
    )
    assert r_snr_prune.status_code == 200
    assert r_snr_prune.json()["accepted"] is False

    r_snr_pass = client.post(
        "/v2/case-linking/snr-gate",
        json={
            "pair_features": {"name_sim": 0.95, "both_have_payment": 1.0, "same_payment": 0.0},
            "predicted_relation": "payment_redirect",
            "predicted_prob": 0.996,
            "fast_mode": "single_t20",
        },
    )
    assert r_snr_pass.status_code == 200
    assert r_snr_pass.json()["accepted"] is True
    assert r_snr_pass.json()["relation"] == "payment_redirect"
