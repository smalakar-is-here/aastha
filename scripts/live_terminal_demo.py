#!/usr/bin/env python3
"""2-Second Live Terminal Demo for Project AASTHA v0.2.0 (UIU CSE SE Lab)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

PACK_ROOT = Path(__file__).resolve().parents[1]
ML_SRC = PACK_ROOT / "ml" / "src"
if str(ML_SRC) not in sys.path:
    sys.path.insert(0, str(ML_SRC))

from aastha_ml.document_ai.cw_alg import ConfusionWeightedLexiconGate  # noqa: E402
from aastha_ml.risk.monce_tri import AttestationGuard, MonceTriScorer, MondrianConformalTriage  # noqa: E402


def main() -> None:
    data = json.loads((PACK_ROOT / "ml/data/demo_cases/bangladesh_demo_campaigns_v020.json").read_text(encoding="utf-8"))
    scorer = MonceTriScorer()
    guard = AttestationGuard()
    triage = MondrianConformalTriage(alpha=0.03)
    cw_alg = ConfusionWeightedLexiconGate()

    print("=== PROJECT AASTHA v0.2.0 LIVE ML TRIAGE DEMO ===")
    for c in data["campaigns"]:
        forged = bool(c.get("forged_sybil"))
        att = {"campaign_id": c["campaign_id"], "linked_campaign_id": "FAKE", "moderator_id": "spoof", "issued_at": "2026-12-14", "signature_hex": "0" * 64} if forged else None
        att_ok = guard.verify_benign_link_attestation(att, expected_campaign_id=c["campaign_id"]) if att else False
        res_tuple = scorer.score_features(
            {
                "document_reuse_score": c["document_reuse_score"],
                "payment_redirect_prob": c["payment_redirect_prob"],
                "ocr_mismatch_score": c["ocr_mismatch_score"],
            },
            benign_link_strength=c["benign_link_strength"],
            benign_link_attestation_valid=att_ok,
        )
        score, discount = res_tuple[0], res_tuple[1]
        decision, _ = triage.route(score, script=c["script"])
        sybil_tag = " [SYBIL BLOCKED]" if (forged and not att_ok and discount == 0.0) else ""
        print(f"  {c['campaign_id']} ({c['script']:6s}) | risk={score:.3f} | {decision.value:12s}{sybil_tag} | {c['title']}")

    print("\n=== CW-ALG v3 CLINICAL PRESCRIPTION OCR GATE ===")
    for rx in data["prescriptions"]:
        res = cw_alg.evaluate(raw_text=rx["raw_text"], ocr_confidence=rx["ocr_confidence"])
        print(f"  raw='{rx['raw_text']:16s}' -> resolved={str(res.resolved_text):12s} | conf={res.calibrated_confidence:.3f} | {res.triage_decision.value}")


if __name__ == "__main__":
    main()
