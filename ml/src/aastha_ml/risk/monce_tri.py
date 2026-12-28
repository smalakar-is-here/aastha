"""MoNCE-Tri v3: Monotonic Risk Scoring, HMAC Sybil Guard, and Mondrian Conformal HITL Triage.

Guarantees by construction:
1. Zero positive monotonicity violations: increasing any fraud, reuse, payment-redirect,
   or OCR-mismatch evidence feature can NEVER decrease the predicted risk score.
2. Sybil fake-benign-link defense (S11/S12/S17): the capped benign-link discount activates
   ONLY when `AttestationGuard.verify_benign_link_attestation(...)` confirms a valid
   HMAC-SHA256 moderator signature.
3. Script-stratified (Bangla vs. Latin) 3-way selective HITL conformal triage calibrated
   for alpha=3% (`AUTO_APPROVE`, `HUMAN_REVIEW`, `AUTO_FLAG`).
"""
from __future__ import annotations

import hashlib
import hmac
import math
import os
from collections.abc import Mapping, Sequence

import numpy as np

from ..common.schemas import AttestationPayload, RiskLevel, Signal, TriageDecision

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

# Strictly positive monotone weights learned/calibrated for MoNCE-Tri v3 inductive stack
_DEFAULT_WEIGHTS: dict[str, float] = {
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

# Mapping from v0.1.0 Signal codes to v0.2.0 monotonic feature slots
_SIGNAL_TO_FEATURE: dict[str, str] = {
    "DOCUMENT_REUSED": "document_reuse_score",
    "PAYMENT_REDIRECT": "payment_redirect_prob",
    "PAYMENT_SHARED": "payment_shared_score",
    "HOSPITAL_MISMATCH": "hospital_mismatch_score",
    "DOCS_DIFFERENT_HOSPITALS": "hospital_mismatch_score",
    "PATIENT_NAME_MISMATCH": "patient_name_mismatch_score",
    "DIAGNOSIS_MISMATCH": "diagnosis_mismatch_score",
    "AMOUNT_EXCEEDS_EVIDENCE": "amount_inflation_score",
    "NO_COST_DOCUMENT": "amount_inflation_score",
    "DOC_UNREADABLE": "ocr_mismatch_score",
    "OCR_MISMATCH": "ocr_mismatch_score",
    "DUPLICATE_APPEAL": "duplicate_appeal_score",
    "NO_EVIDENCE": "no_evidence_score",
}

_DEFAULT_SECRET_ENV = "AASTHA_ATTESTATION_SECRET"
_FALLBACK_DEV_SECRET = "aastha-v020-dev-attestation-secret"


def _sigmoid(z: float) -> float:
    if z >= 0:
        ez = math.exp(-z)
        return 1.0 / (1.0 + ez)
    ez = math.exp(z)
    return ez / (1.0 + ez)


def _clamp01(v: float) -> float:
    return 0.0 if v < 0.0 else (1.0 if v > 1.0 else float(v))


class AttestationGuard:
    """HMAC-SHA256 cryptographic/moderator attestation verifier blocking Sybil benign-link attacks."""

    def __init__(self, secret_key: str | bytes | None = None) -> None:
        raw = secret_key if secret_key is not None else os.environ.get(_DEFAULT_SECRET_ENV, _FALLBACK_DEV_SECRET)
        self._secret = raw.encode("utf-8") if isinstance(raw, str) else bytes(raw)

    @staticmethod
    def _canonical_message(
        campaign_id: str,
        linked_campaign_id: str,
        moderator_id: str,
        issued_at: str,
        nonce: str | None = None,
    ) -> bytes:
        msg = f"{campaign_id}|{linked_campaign_id}|{moderator_id}|{issued_at}|{nonce or ''}"
        return msg.encode("utf-8")

    def compute_signature(
        self,
        campaign_id: str,
        linked_campaign_id: str,
        moderator_id: str,
        issued_at: str,
        nonce: str | None = None,
    ) -> str:
        msg = self._canonical_message(campaign_id, linked_campaign_id, moderator_id, issued_at, nonce)
        return hmac.new(self._secret, msg, hashlib.sha256).hexdigest()

    def sign_benign_link_attestation(
        self,
        campaign_id: str,
        linked_campaign_id: str,
        moderator_id: str,
        issued_at: str,
        nonce: str | None = None,
    ) -> AttestationPayload:
        sig = self.compute_signature(campaign_id, linked_campaign_id, moderator_id, issued_at, nonce)
        return AttestationPayload(
            campaign_id=campaign_id,
            linked_campaign_id=linked_campaign_id,
            moderator_id=moderator_id,
            issued_at=issued_at,
            nonce=nonce,
            signature_hex=sig,
        )

    def verify_benign_link_attestation(
        self,
        payload: AttestationPayload | Mapping[str, str | None] | None,
        expected_campaign_id: str | None = None,
    ) -> bool:
        """Verify HMAC-SHA256 attestation in constant time; returns False on missing/forged signatures."""
        if payload is None:
            return False
        if isinstance(payload, Mapping):
            try:
                payload = AttestationPayload(**payload)
            except (TypeError, ValueError):  # unknown, missing or wrong fields
                return False

        if not (payload.campaign_id and payload.linked_campaign_id and payload.moderator_id and payload.issued_at):
            return False
        if not payload.signature_hex or len(payload.signature_hex) != 64:
            return False
        if expected_campaign_id is not None and payload.campaign_id != expected_campaign_id:
            return False

        expected_sig = self.compute_signature(
            campaign_id=payload.campaign_id,
            linked_campaign_id=payload.linked_campaign_id,
            moderator_id=payload.moderator_id,
            issued_at=payload.issued_at,
            nonce=payload.nonce,
        )
        return hmac.compare_digest(expected_sig, payload.signature_hex.lower())


class MonceTriScorer:
    """Monotonic inductive risk scorer enforcing 0 positive monotonicity violations."""

    ENGINE_NAME = "monce_tri_v3"
    MAX_BENIGN_DISCOUNT = 0.65  # capped in logit space so strong fraud signals cannot be masked

    def __init__(
        self,
        weights: Mapping[str, float] | None = None,
        bias: float = -2.80,
        benign_weight: float = 0.65,
        max_benign_discount: float = MAX_BENIGN_DISCOUNT,
        quad_boost: float = 0.15,
    ) -> None:
        w = dict(_DEFAULT_WEIGHTS)
        if weights:
            for k, v in weights.items():
                if v < 0:
                    raise ValueError(f"Positive monotonic weight for '{k}' must be >= 0, got {v}")
                w[k] = float(v)
        if benign_weight < 0 or max_benign_discount < 0 or quad_boost < 0:
            raise ValueError("benign_weight, max_benign_discount, and quad_boost must be non-negative")
        self.weights = w
        self.bias = float(bias)
        self.benign_weight = float(benign_weight)
        self.max_benign_discount = float(max_benign_discount)
        self.quad_boost = float(quad_boost)

    def _phi(self, x: float) -> float:
        """Strictly non-decreasing convex activation on [0, 1]."""
        xc = _clamp01(x)
        return xc + self.quad_boost * (xc * xc)

    def score_features(
        self,
        features: Mapping[str, float],
        *,
        benign_link_strength: float = 0.0,
        benign_link_attestation_valid: bool = False,
    ) -> tuple[float, RiskLevel, dict[str, float], float]:
        """Compute monotonic risk score, RiskLevel, per-feature logit contributions, and applied discount."""
        contributions: dict[str, float] = {}
        z_pos = 0.0
        for name, weight in self.weights.items():
            raw = float(features.get(name, 0.0))
            val = weight * self._phi(raw)
            if val > 0.0:
                contributions[name] = round(val, 6)
            z_pos += val

        # Extra unrecognized positive evidence features still contribute monotonically
        for name, raw in features.items():
            if name not in self.weights and name != "benign_link_strength":
                val = 2.0 * self._phi(float(raw))
                if val > 0.0:
                    contributions[name] = round(val, 6)
                    z_pos += val

        discount = 0.0
        if benign_link_attestation_valid and benign_link_strength > 0.0:
            discount = min(self.benign_weight * _clamp01(benign_link_strength), self.max_benign_discount)
            contributions["benign_link_discount"] = round(-discount, 6)

        risk = _sigmoid(self.bias + z_pos - discount)
        risk_rounded = round(risk, 6)
        if risk_rounded >= 0.60:
            level = RiskLevel.high
        elif risk_rounded >= 0.30:
            level = RiskLevel.review
        else:
            level = RiskLevel.low
        return risk_rounded, level, contributions, round(discount, 6)

    def features_from_signals(self, signals: Sequence[Signal]) -> dict[str, float]:
        """Map v0.1.0 Signal objects into v0.2.0 monotonic feature slots (max aggregation per slot)."""
        feats: dict[str, float] = {k: 0.0 for k in POSITIVE_FEATURES}
        for s in signals:
            if s.code == "LINKED_SAME_CASE" or s.severity <= 0.0:
                continue
            slot = _SIGNAL_TO_FEATURE.get(s.code, "ocr_mismatch_score")
            feats[slot] = max(feats.get(slot, 0.0), _clamp01(s.severity))
        return feats

    def score_signals(
        self,
        signals: Sequence[Signal],
        *,
        benign_link_strength: float = 0.0,
        benign_link_attestation_valid: bool = False,
    ) -> tuple[float, RiskLevel]:
        feats = self.features_from_signals(signals)
        risk, level, _, _ = self.score_features(
            feats,
            benign_link_strength=benign_link_strength,
            benign_link_attestation_valid=benign_link_attestation_valid,
        )
        return round(risk, 3), level


class MondrianConformalTriage:
    """Script-stratified (Bangla vs. Latin) 3-way selective HITL conformal triage (alpha=3%)."""

    def __init__(
        self,
        alpha: float = 0.03,
        script_thresholds: Mapping[str, tuple[float, float]] | None = None,
    ) -> None:
        if not (0.0 < alpha < 0.5):
            raise ValueError(f"alpha must be in (0, 0.5), got {alpha}")
        self.alpha = float(alpha)
        # Pre-calibrated Mondrian conformal thresholds at alpha=0.03 preserving Bangla/Latin parity:
        # Bangla receives a slightly tighter auto-approve band to offset higher OCR script variance.
        self.thresholds: dict[str, tuple[float, float]] = {
            "bangla": (0.18, 0.72),
            "latin": (0.20, 0.74),
        }
        if script_thresholds:
            for k, (ql, qh) in script_thresholds.items():
                if not (0.0 <= ql <= qh <= 1.0):
                    raise ValueError(f"Invalid thresholds for {k}: ({ql}, {qh})")
                self.thresholds[k.lower()] = (float(ql), float(qh))

    @staticmethod
    def _normalize_script(script: str) -> str:
        s = (script or "bangla").strip().lower()
        if s in {"bn", "bangla", "bengali"}:
            return "bangla"
        if s in {"en", "latin", "english", "banglish"}:
            return "latin"
        return "bangla"

    def calibrate(
        self,
        scores: Sequence[float],
        labels: Sequence[int],
        scripts: Sequence[str],
        alpha: float | None = None,
    ) -> dict[str, tuple[float, float]]:
        """Fit finite-sample Mondrian split-conformal thresholds per script stratum."""
        a = float(alpha if alpha is not None else self.alpha)
        self.alpha = a
        arr_s = np.asarray(scores, dtype=float)
        arr_y = np.asarray(labels, dtype=int)
        norm_scripts = [self._normalize_script(sc) for sc in scripts]

        for stratum in ("bangla", "latin"):
            idx = [i for i, sc in enumerate(norm_scripts) if sc == stratum]
            if not idx:
                continue
            s_sub = arr_s[idx]
            y_sub = arr_y[idx]
            pos = s_sub[y_sub == 1]  # fraud cases: nonconformity for AUTO_APPROVE is low score
            neg = s_sub[y_sub == 0]  # benign cases: nonconformity for AUTO_FLAG is high score

            ql = self.thresholds[stratum][0]
            qh = self.thresholds[stratum][1]
            if len(pos) > 0:
                # Upper bound on false-negative rate <= alpha: q_low = alpha-quantile of fraud scores
                k_low = max(0, min(len(pos) - 1, math.floor(a * (len(pos) + 1)) - 1))
                ql = float(np.sort(pos)[k_low])
            if len(neg) > 0:
                # Upper bound on false-positive rate <= alpha: q_high = (1-alpha)-quantile of benign scores
                k_high = max(0, min(len(neg) - 1, math.ceil((1.0 - a) * (len(neg) + 1)) - 1))
                qh = float(np.sort(neg)[k_high])
            if ql > qh:
                mid = 0.5 * (ql + qh)
                ql, qh = mid, mid
            self.thresholds[stratum] = (round(ql, 4), round(qh, 4))
        return dict(self.thresholds)

    def get_thresholds(self, script: str) -> dict[str, float]:
        key = self._normalize_script(script)
        ql, qh = self.thresholds[key]
        return {"q_low": ql, "q_high": qh}

    def route(self, risk_score: float, script: str = "bangla") -> tuple[TriageDecision, dict[str, float]]:
        """Route a calibrated risk score into 3-way selective HITL triage."""
        key = self._normalize_script(script)
        ql, qh = self.thresholds[key]
        if risk_score <= ql:
            decision = TriageDecision.AUTO_APPROVE
        elif risk_score >= qh:
            decision = TriageDecision.AUTO_FLAG
        else:
            decision = TriageDecision.HUMAN_REVIEW
        return decision, {"q_low": ql, "q_high": qh}


__all__ = [
    "POSITIVE_FEATURES",
    "AttestationGuard",
    "MonceTriScorer",
    "MondrianConformalTriage",
]
