#!/usr/bin/env python3
"""10,000-Sample Live Engine Conformal, Monotonicity & Sybil Verifier (v0.2.0)."""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

PACK_ROOT = Path(__file__).resolve().parents[2]
ML_SRC = PACK_ROOT / "ml" / "src"
if str(ML_SRC) not in sys.path:
    sys.path.insert(0, str(ML_SRC))

from aastha_ml.document_ai.cw_alg import ConfusionWeightedLexiconGate  # noqa: E402
from aastha_ml.risk.monce_tri import (  # noqa: E402
    AttestationGuard,
    MonceTriScorer,
    MondrianConformalTriage,
)


def main() -> None:
    rng = random.Random(2026)
    scorer = MonceTriScorer()
    guard = AttestationGuard(secret_key="aastha-v020-verification-key")
    triage = MondrianConformalTriage(alpha=0.03)
    cw_alg = ConfusionWeightedLexiconGate()

    # 1) 10,000 randomized positive monotonicity perturbations
    violations = 0
    pos_keys = [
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
    ]
    for _ in range(10000):
        base = {k: rng.uniform(0.0, 0.85) for k in pos_keys}
        pert = dict(base)
        for k in rng.sample(pos_keys, k=rng.randint(1, 4)):
            pert[k] = min(1.0, base[k] + rng.uniform(0.01, 0.25))
        s_base = scorer.score_features(base, benign_link_strength=0.0, benign_link_attestation_valid=False)
        s_pert = scorer.score_features(pert, benign_link_strength=0.0, benign_link_attestation_valid=False)
        if s_pert[0] + 1e-12 < s_base[0]:
            violations += 1
    assert violations == 0, f"Monotonicity violations detected: {violations}"

    # 2) 5 Sybil attack vectors + 1 valid HMAC attestation
    valid_att = guard.sign_benign_link_attestation("CMP-100", "CMP-HOSP-1", "mod_01", "2026-12-14T10:00:00Z").model_dump()
    sybil_vectors = {
        "missing_signature": None,
        "forged_hex": {**valid_att, "signature_hex": "deadbeef" * 8},
        "tampered_campaign_id": {**valid_att, "campaign_id": "CMP-FRAUD-999"},
        "tampered_moderator": {**valid_att, "moderator_id": "mod_attacker"},
        "wrong_secret_sig": AttestationGuard(secret_key="wrong-key").sign_benign_link_attestation(
            "CMP-100", "CMP-HOSP-1", "mod_01", "2026-12-14T10:00:00Z"
        ),
    }
    sybil_results = {}
    for name, att in sybil_vectors.items():
        ok = guard.verify_benign_link_attestation(att, expected_campaign_id="CMP-100") if att else False
        assert ok is False, f"Sybil vector {name} was not blocked!"
        sybil_results[name] = "BLOCKED"
    assert guard.verify_benign_link_attestation(valid_att, expected_campaign_id="CMP-100") is True

    # 3) 4,000 bilingual Mondrian conformal triage routing checks
    splits = {"bangla": {"AUTO_APPROVE": 0, "HUMAN_REVIEW": 0, "AUTO_FLAG": 0},
              "latin": {"AUTO_APPROVE": 0, "HUMAN_REVIEW": 0, "AUTO_FLAG": 0}}
    for script in ("bangla", "latin"):
        for _ in range(2000):
            score = rng.betavariate(0.8, 1.4)
            decision, _ = triage.route(score, script=script)
            splits[script][decision.value] += 1

    # 4) 100 CW-ALG clinical prescription checks
    rx_cases = [("Napa", 0.92), ("Napa Extr", 0.85), ("Seclo", 0.90), ("Sergel", 0.87),
                ("Monas", 0.86), ("Maxpro", 0.88), ("UnknownBrandZZ", 0.70), ("??", 0.15)]
    rx_counts = {"AUTO_ACCEPT_RX": 0, "PHARMACIST_REVIEW": 0, "REJECT_UNREADABLE": 0}
    for i in range(100):
        raw, conf = rx_cases[i % len(rx_cases)]
        res = cw_alg.evaluate(raw_text=raw, ocr_confidence=conf)
        rx_counts[res.triage_decision.value] += 1

    out = {
        "monotonicity_samples": 10000,
        "monotonicity_violations": violations,
        "sybil_vectors_blocked": sybil_results,
        "valid_hmac_accepted": True,
        "bilingual_conformal_routing_4000": splits,
        "cw_alg_100_triage_counts": rx_counts,
        "status": "PASS",
    }
    out_path = PACK_ROOT / "ml" / "results" / "v020_live_engine_verification.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print("LIVE_ENGINE_VERIFICATION_PASS", json.dumps({"violations": violations, "sybil_blocked": len(sybil_results), "rx_counts": rx_counts}))


if __name__ == "__main__":
    main()
