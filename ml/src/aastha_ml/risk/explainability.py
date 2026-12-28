"""Monotonic Explainability & Actionable Counterfactual Recourse for MoNCE-Tri v3.

Provides two production-grade modules built directly on top of ``MonceTriScorer``,
``MondrianConformalTriage``, and ``AttestationGuard``:

1. ``MonotonicAttributionEngine``:
   Computes exact additive probability-space feature attributions via closed-form
   path integration along the logit-additive scoring function:

       phi_k = c_k * (sigma(z) - sigma(z_0)) / (z - z_0)

   where ``z_0 = scorer.bias`` is the zero-evidence baseline logit and ``c_k`` is
   each feature's monotonic logit contribution (or ``-discount`` for a verified
   HMAC-SHA256 benign-link attestation). Because ``sigma`` is strictly increasing,
   the path multiplier is strictly positive everywhere, guaranteeing by construction:
   - Exact completeness: ``sum(attributions) == risk_score - baseline_score``.
   - Strict sign faithfulness: ``phi_i >= 0`` for all positive fraud features and
     ``phi_benign <= 0`` for verified HMAC benign-link discounts.
   - Dummy axiom: zero-valued features receive exactly ``0.0`` attribution.

2. ``CounterfactualRecourseGenerator``:
   For any campaign routed to ``HUMAN_REVIEW`` or ``AUTO_FLAG``, synthesizes a
   minimal, human-readable verification recourse plan that lowers the risk score
   toward ``AUTO_APPROVE`` while strictly enforcing structural monotonicity:
   - Positive fraud features may only be reduced through verifiable documentary
     or institutional remediation (never increased, never evasive).
   - Benign-link discounts are recommended exclusively via moderator HMAC-SHA256
     attestation (``AttestationGuard``), preventing Sybil evasion guidance.
   - Campaigns already routed to ``AUTO_APPROVE`` receive an empty recourse plan.
"""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from ..common.schemas import AttestationPayload, RiskLevel, Signal, TriageDecision
from .monce_tri import (
    POSITIVE_FEATURES,
    AttestationGuard,
    MonceTriScorer,
    MondrianConformalTriage,
    _clamp01,
    _sigmoid,
)

BENIGN_DISCOUNT_KEY = "benign_link_discount"

# Human-readable, strictly verification-oriented remediation templates (zero evasion guidance).
_FEATURE_RECOURSE_TEMPLATES: dict[str, tuple[str, bool]] = {
    "ocr_mismatch_score": (
        "Provide hospital-verified discharge summary or clear printed clinical record to reduce `ocr_mismatch_score` below {target:.2f}",
        False,
    ),
    "no_evidence_score": (
        "Upload signed medical documentation (hospital cost estimate, diagnostic report, or prescription) to reduce `no_evidence_score` below {target:.2f}",
        False,
    ),
    "hospital_mismatch_score": (
        "Submit an official hospital admission or referral letter confirming the treating facility to reduce `hospital_mismatch_score` below {target:.2f}",
        False,
    ),
    "patient_name_mismatch_score": (
        "Provide a government ID or hospital registration record matching the patient's legal name to reduce `patient_name_mismatch_score` below {target:.2f}",
        False,
    ),
    "diagnosis_mismatch_score": (
        "Provide a physician-signed diagnostic summary confirming the stated medical condition to reduce `diagnosis_mismatch_score` below {target:.2f}",
        False,
    ),
    "amount_inflation_score": (
        "Submit an itemized hospital cost estimate or align the fundraising target with documented bills to reduce `amount_inflation_score` below {target:.2f}",
        False,
    ),
    "duplicate_appeal_score": (
        "Consolidate duplicate campaign postings or provide moderator-verified family authorization to reduce `duplicate_appeal_score` below {target:.2f}",
        False,
    ),
    "payment_shared_score": (
        "Provide a verified hospital billing account or moderator-confirmed custodian attestation to reduce `payment_shared_score` below {target:.2f}",
        True,
    ),
    "document_reuse_score": (
        "Submit original hospital-stamped medical records directly for authorized moderator verification to resolve `document_reuse_score` below {target:.2f}",
        True,
    ),
    "payment_redirect_prob": (
        "Verify the beneficiary disbursement account directly with the treating hospital and authorized moderator to resolve `payment_redirect_prob` below {target:.2f}",
        True,
    ),
}

_DEFAULT_EXTRA_FEATURE_TEMPLATE = (
    "Submit verifiable supporting documentation for moderator review to reduce `{feature}` below {target:.2f}"
)


@dataclass(frozen=True)
class FeatureAttribution:
    """Exact marginal attribution for a single feature or verified benign-link discount."""

    feature: str
    raw_value: float
    logit_contribution: float
    risk_contribution: float
    is_benign_discount: bool = False

    @property
    def direction(self) -> str:
        if self.risk_contribution > 0.0:
            return "risk_increasing"
        if self.risk_contribution < 0.0:
            return "risk_decreasing"
        return "neutral"

    def to_dict(self) -> dict[str, Any]:
        return {
            "feature": self.feature,
            "raw_value": self.raw_value,
            "logit_contribution": round(self.logit_contribution, 6),
            "risk_contribution": round(self.risk_contribution, 6),
            "is_benign_discount": self.is_benign_discount,
            "direction": self.direction,
        }


@dataclass(frozen=True)
class AttributionReport:
    """Complete exact additive attribution report for a MoNCE-Tri v3 prediction."""

    baseline_score: float
    risk_score: float
    score_delta: float
    risk_level: RiskLevel
    triage_decision: TriageDecision
    script: str
    conformal_thresholds: dict[str, float]
    attributions: dict[str, float]
    logit_contributions: dict[str, float]
    feature_details: tuple[FeatureAttribution, ...]
    benign_link_attestation_valid: bool
    benign_discount_logit: float
    benign_discount_risk: float
    sybil_attack_blocked: bool

    def top_k_drivers(
        self,
        k: int = 3,
        *,
        include_benign_discount: bool = False,
    ) -> list[FeatureAttribution]:
        """Return the top-k risk drivers ranked by descending marginal contribution."""
        if k <= 0:
            return []
        if include_benign_discount:
            ranked = sorted(
                (d for d in self.feature_details if abs(d.risk_contribution) > 0.0),
                key=lambda d: (-abs(d.risk_contribution), d.feature),
            )
            return ranked[:k]

        positive_drivers = [
            d
            for d in self.feature_details
            if not d.is_benign_discount and d.risk_contribution > 0.0
        ]
        positive_drivers.sort(key=lambda d: (-d.risk_contribution, d.feature))
        return positive_drivers[:k]

    def to_dict(self) -> dict[str, Any]:
        return {
            "baseline_score": round(self.baseline_score, 6),
            "risk_score": round(self.risk_score, 6),
            "score_delta": round(self.score_delta, 6),
            "risk_level": self.risk_level.value,
            "triage_decision": self.triage_decision.value,
            "script": self.script,
            "conformal_thresholds": dict(self.conformal_thresholds),
            "attributions": {k: round(v, 6) for k, v in self.attributions.items()},
            "logit_contributions": {k: round(v, 6) for k, v in self.logit_contributions.items()},
            "benign_link_attestation_valid": self.benign_link_attestation_valid,
            "benign_discount_logit": round(self.benign_discount_logit, 6),
            "benign_discount_risk": round(self.benign_discount_risk, 6),
            "sybil_attack_blocked": self.sybil_attack_blocked,
            "top_drivers": [d.to_dict() for d in self.top_k_drivers(k=5)],
        }


@dataclass(frozen=True)
class RecourseStep:
    """A single monotonic, verification-bound counterfactual recourse action."""

    feature: str
    current_value: float
    target_value: float
    estimated_risk_reduction: float
    instruction: str
    requires_moderator_verification: bool = False
    is_benign_attestation: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "feature": self.feature,
            "current_value": round(self.current_value, 4),
            "target_value": round(self.target_value, 4),
            "estimated_risk_reduction": round(self.estimated_risk_reduction, 6),
            "instruction": self.instruction,
            "requires_moderator_verification": self.requires_moderator_verification,
            "is_benign_attestation": self.is_benign_attestation,
        }


@dataclass(frozen=True)
class RecoursePlan:
    """Minimal counterfactual recourse plan preserving structural monotonicity."""

    current_decision: TriageDecision
    target_decision: TriageDecision
    projected_decision: TriageDecision
    current_risk_score: float
    projected_risk_score: float
    target_threshold: float
    script: str
    steps: tuple[RecourseStep, ...]
    counterfactual_features: dict[str, float]
    requires_hmac_attestation: bool
    achieved_target: bool

    @property
    def is_empty(self) -> bool:
        return len(self.steps) == 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "current_decision": self.current_decision.value,
            "target_decision": self.target_decision.value,
            "projected_decision": self.projected_decision.value,
            "current_risk_score": round(self.current_risk_score, 6),
            "projected_risk_score": round(self.projected_risk_score, 6),
            "target_threshold": round(self.target_threshold, 6),
            "script": self.script,
            "steps": [s.to_dict() for s in self.steps],
            "requires_hmac_attestation": self.requires_hmac_attestation,
            "achieved_target": self.achieved_target,
        }


class MonotonicAttributionEngine:
    """Exact additive feature attribution engine on top of ``MonceTriScorer``."""

    def __init__(
        self,
        scorer: MonceTriScorer | None = None,
        triage: MondrianConformalTriage | None = None,
        attestation_guard: AttestationGuard | None = None,
    ) -> None:
        self.scorer = scorer or MonceTriScorer()
        self.triage = triage or MondrianConformalTriage()
        self.attestation_guard = attestation_guard or AttestationGuard()

    @property
    def baseline_score(self) -> float:
        """Exact baseline risk score when all positive evidence features are 0."""
        return _sigmoid(self.scorer.bias)

    def _resolve_attestation(
        self,
        *,
        benign_link_attestation_valid: bool,
        attestation: AttestationPayload | Mapping[str, str | None] | None,
        expected_campaign_id: str | None,
    ) -> bool:
        if attestation is not None:
            return self.attestation_guard.verify_benign_link_attestation(
                attestation,
                expected_campaign_id=expected_campaign_id,
            )
        return bool(benign_link_attestation_valid)

    def _feature_weight(self, name: str) -> float:
        return float(self.scorer.weights.get(name, 2.0))

    def explain(
        self,
        features: Mapping[str, float],
        *,
        script: str = "bangla",
        benign_link_strength: float = 0.0,
        benign_link_attestation_valid: bool = False,
        attestation: AttestationPayload | Mapping[str, str | None] | None = None,
        expected_campaign_id: str | None = None,
    ) -> AttributionReport:
        """Compute exact additive risk attributions summing cleanly to ``risk_score - baseline_score``."""
        att_valid = self._resolve_attestation(
            benign_link_attestation_valid=benign_link_attestation_valid,
            attestation=attestation,
            expected_campaign_id=expected_campaign_id,
        )

        # Mirror MonceTriScorer.score_features exactly in unrounded logit space
        raw_values: dict[str, float] = {}
        logit_contribs: dict[str, float] = {}
        z_pos = 0.0

        for name, weight in self.scorer.weights.items():
            raw = _clamp01(float(features.get(name, 0.0)))
            c_val = weight * self.scorer._phi(raw)
            raw_values[name] = raw
            logit_contribs[name] = c_val
            z_pos += c_val

        for name, raw_in in features.items():
            if name not in self.scorer.weights and name != "benign_link_strength":
                raw = _clamp01(float(raw_in))
                c_val = 2.0 * self.scorer._phi(raw)
                raw_values[name] = raw
                logit_contribs[name] = c_val
                z_pos += c_val

        benign_clamped = _clamp01(float(benign_link_strength))
        sybil_blocked = benign_clamped > 0.0 and not att_valid
        discount_logit = 0.0
        if att_valid and benign_clamped > 0.0:
            discount_logit = min(
                self.scorer.benign_weight * benign_clamped,
                self.scorer.max_benign_discount,
            )

        z_base = self.scorer.bias
        delta_z = z_pos - discount_logit
        z_total = z_base + delta_z

        p_base = _sigmoid(z_base)
        p_total = _sigmoid(z_total)
        score_delta = p_total - p_base

        # Exact closed-form path integral of sigmoid'(z_base + t * delta_z) over t in [0, 1].
        # Strictly positive everywhere because sigmoid is strictly increasing.
        if abs(delta_z) > 1e-12:
            path_scale = score_delta / delta_z
        else:
            path_scale = p_base * (1.0 - p_base)

        attributions: dict[str, float] = {}
        details: list[FeatureAttribution] = []

        for name, c_val in logit_contribs.items():
            r_val = c_val * path_scale
            attributions[name] = r_val
            details.append(
                FeatureAttribution(
                    feature=name,
                    raw_value=raw_values[name],
                    logit_contribution=c_val,
                    risk_contribution=r_val,
                    is_benign_discount=False,
                )
            )

        benign_discount_risk = 0.0
        if discount_logit > 0.0:
            logit_contribs[BENIGN_DISCOUNT_KEY] = -discount_logit
            benign_discount_risk = -discount_logit * path_scale
            attributions[BENIGN_DISCOUNT_KEY] = benign_discount_risk
            details.append(
                FeatureAttribution(
                    feature=BENIGN_DISCOUNT_KEY,
                    raw_value=benign_clamped,
                    logit_contribution=-discount_logit,
                    risk_contribution=benign_discount_risk,
                    is_benign_discount=True,
                )
            )

        details.sort(key=lambda d: (-d.risk_contribution, d.feature))

        # Align RiskLevel and TriageDecision with MonceTriScorer / MondrianConformalTriage
        risk_rounded = round(p_total, 6)
        if risk_rounded >= 0.60:
            risk_level = RiskLevel.high
        elif risk_rounded >= 0.30:
            risk_level = RiskLevel.review
        else:
            risk_level = RiskLevel.low

        triage_decision, thresholds = self.triage.route(risk_rounded, script=script)

        return AttributionReport(
            baseline_score=p_base,
            risk_score=p_total,
            score_delta=score_delta,
            risk_level=risk_level,
            triage_decision=triage_decision,
            script=self.triage._normalize_script(script),
            conformal_thresholds=thresholds,
            attributions=attributions,
            logit_contributions=logit_contribs,
            feature_details=tuple(details),
            benign_link_attestation_valid=att_valid,
            benign_discount_logit=discount_logit,
            benign_discount_risk=benign_discount_risk,
            sybil_attack_blocked=sybil_blocked,
        )

    def explain_signals(
        self,
        signals: Sequence[Signal],
        *,
        script: str = "bangla",
        benign_link_strength: float = 0.0,
        benign_link_attestation_valid: bool = False,
        attestation: AttestationPayload | Mapping[str, str | None] | None = None,
        expected_campaign_id: str | None = None,
    ) -> AttributionReport:
        """Compute exact additive attributions directly from v0.1.0 ``Signal`` objects."""
        feats = self.scorer.features_from_signals(signals)
        return self.explain(
            feats,
            script=script,
            benign_link_strength=benign_link_strength,
            benign_link_attestation_valid=benign_link_attestation_valid,
            attestation=attestation,
            expected_campaign_id=expected_campaign_id,
        )

    def top_k_drivers(
        self,
        features: Mapping[str, float],
        k: int = 3,
        **kwargs: Any,
    ) -> list[FeatureAttribution]:
        """Convenience helper returning the top-k positive risk drivers."""
        return self.explain(features, **kwargs).top_k_drivers(k=k)


class CounterfactualRecourseGenerator:
    """Minimal, structurally monotonic counterfactual recourse generator for MoNCE-Tri v3.

    Guarantees by construction:
    - ``AUTO_APPROVE`` campaigns always receive an empty recourse plan.
    - Every positive-feature recourse step strictly lowers the feature value
      (``0.0 <= target_value < current_value``) via legitimate documentary or
      institutional verification—never fraudulent evasion.
    - Any benign-link recourse step requires a valid moderator HMAC-SHA256
      attestation (never suggesting unattested Sybil links).
    """

    def __init__(
        self,
        scorer: MonceTriScorer | None = None,
        triage: MondrianConformalTriage | None = None,
        attestation_guard: AttestationGuard | None = None,
        *,
        attribution_engine: MonotonicAttributionEngine | None = None,
        safety_margin: float = 1e-4,
    ) -> None:
        if attribution_engine is not None:
            self.engine = attribution_engine
            self.scorer = attribution_engine.scorer
            self.triage = attribution_engine.triage
            self.attestation_guard = attribution_engine.attestation_guard
        else:
            self.scorer = scorer or MonceTriScorer()
            self.triage = triage or MondrianConformalTriage()
            self.attestation_guard = attestation_guard or AttestationGuard()
            self.engine = MonotonicAttributionEngine(
                scorer=self.scorer,
                triage=self.triage,
                attestation_guard=self.attestation_guard,
            )
        self.safety_margin = max(0.0, float(safety_margin))

    def _inv_phi(self, y: float) -> float:
        """Exact analytical inverse of ``MonceTriScorer._phi(x) = x + quad_boost * x^2`` on [0, 1]."""
        if y <= 0.0:
            return 0.0
        a = self.scorer.quad_boost
        if a <= 0.0:
            return _clamp01(y)
        disc = 1.0 + 4.0 * a * y
        x = (-1.0 + math.sqrt(disc)) / (2.0 * a)
        return _clamp01(x)

    @staticmethod
    def _logit(p: float) -> float:
        pc = min(max(p, 1e-9), 1.0 - 1e-9)
        return math.log(pc / (1.0 - pc))

    @staticmethod
    def _format_feature_instruction(feature: str, target_value: float) -> tuple[str, bool]:
        if feature in _FEATURE_RECOURSE_TEMPLATES:
            template, requires_mod = _FEATURE_RECOURSE_TEMPLATES[feature]
            return template.format(target=target_value), requires_mod
        return _DEFAULT_EXTRA_FEATURE_TEMPLATE.format(feature=feature, target=target_value), True

    def generate(
        self,
        features: Mapping[str, float],
        *,
        script: str = "bangla",
        benign_link_strength: float = 0.0,
        benign_link_attestation_valid: bool = False,
        attestation: AttestationPayload | Mapping[str, str | None] | None = None,
        expected_campaign_id: str | None = None,
        max_steps: int = 5,
        allow_hmac_attestation_step: bool = True,
    ) -> RecoursePlan:
        """Generate minimal, human-readable verification recourse for ``HUMAN_REVIEW``/``AUTO_FLAG``."""
        if max_steps < 1:
            raise ValueError(f"max_steps must be >= 1, got {max_steps}")

        report = self.engine.explain(
            features,
            script=script,
            benign_link_strength=benign_link_strength,
            benign_link_attestation_valid=benign_link_attestation_valid,
            attestation=attestation,
            expected_campaign_id=expected_campaign_id,
        )

        q_low = report.conformal_thresholds["q_low"]
        cf_features: dict[str, float] = {
            k: _clamp01(float(features.get(k, 0.0)))
            for k in set(POSITIVE_FEATURES).union(features.keys())
            if k != "benign_link_strength"
        }

        # AUTO_APPROVE requires zero recourse steps.
        if report.triage_decision == TriageDecision.AUTO_APPROVE:
            return RecoursePlan(
                current_decision=TriageDecision.AUTO_APPROVE,
                target_decision=TriageDecision.AUTO_APPROVE,
                projected_decision=TriageDecision.AUTO_APPROVE,
                current_risk_score=report.risk_score,
                projected_risk_score=report.risk_score,
                target_threshold=q_low,
                script=report.script,
                steps=(),
                counterfactual_features=cf_features,
                requires_hmac_attestation=False,
                achieved_target=True,
            )

        target_p = max(1e-6, q_low - self.safety_margin)
        z_target = self._logit(target_p)

        cf_att_valid = report.benign_link_attestation_valid
        cf_benign_strength = _clamp01(float(benign_link_strength))
        steps: list[RecourseStep] = []
        requires_hmac_step = False

        def _current_score() -> float:
            score_val, _, _, _ = self.scorer.score_features(
                cf_features,
                benign_link_strength=cf_benign_strength,
                benign_link_attestation_valid=cf_att_valid,
            )
            return score_val

        # Step 0 (borderline Sybil / unattested institutional link check):
        # If an unattested link was provided or if a moderator HMAC-attested link alone
        # suffices to clear AUTO_APPROVE, evaluate it cleanly without suggesting Sybil evasion.
        running_score = round(report.risk_score, 6)
        if allow_hmac_attestation_step and not cf_att_valid and self.scorer.max_benign_discount > 0.0:
            candidate_strength = cf_benign_strength if cf_benign_strength > 0.0 else 1.0
            test_score, _, _, test_disc = self.scorer.score_features(
                cf_features,
                benign_link_strength=candidate_strength,
                benign_link_attestation_valid=True,
            )
            # Take the single HMAC attestation step first if it alone achieves AUTO_APPROVE,
            # or if the user already supplied an unattested link (Sybil guard blocked it).
            if test_disc > 0.0 and (test_score <= q_low or report.sybil_attack_blocked):
                cf_att_valid = True
                cf_benign_strength = candidate_strength
                requires_hmac_step = True
                steps.append(
                    RecourseStep(
                        feature=BENIGN_DISCOUNT_KEY,
                        current_value=0.0,
                        target_value=round(candidate_strength, 4),
                        estimated_risk_reduction=max(0.0, running_score - test_score),
                        instruction=(
                            "Obtain moderator HMAC-attested institutional link "
                            "(verified via AttestationGuard) to activate the capped benign-link discount"
                        ),
                        requires_moderator_verification=True,
                        is_benign_attestation=True,
                    )
                )
                running_score = test_score

        # Greedy minimal recourse over active positive fraud drivers in descending risk order.
        positive_drivers = report.top_k_drivers(k=len(report.feature_details))
        for driver in positive_drivers:
            if running_score <= q_low or len(steps) >= max_steps:
                break

            feat = driver.feature
            curr_val = cf_features.get(feat, driver.raw_value)
            if curr_val <= 0.0:
                continue

            weight = self.scorer.weights.get(feat, 2.0)
            if weight <= 0.0:
                continue

            z_curr = self._logit(running_score)
            needed_logit = max(0.0, z_curr - z_target)
            curr_logit_contrib = weight * self.scorer._phi(curr_val)

            if curr_logit_contrib >= needed_logit:
                remaining_phi = max(0.0, (curr_logit_contrib - needed_logit) / weight)
                raw_target = self._inv_phi(remaining_phi)
                # Conservative 2-decimal floor guarantees strict monotonicity and clean thresholds.
                target_val = math.floor(raw_target * 100.0) / 100.0
                target_val = max(0.0, min(target_val, curr_val - 0.01)) if curr_val >= 0.01 else 0.0
            else:
                target_val = 0.0

            # Enforce strict structural monotonicity: target_val < curr_val always.
            if target_val >= curr_val:
                target_val = 0.0

            cf_features[feat] = target_val
            new_score = _current_score()
            reduction = max(0.0, running_score - new_score)

            instruction, requires_mod = self._format_feature_instruction(feat, target_val)
            steps.append(
                RecourseStep(
                    feature=feat,
                    current_value=curr_val,
                    target_value=target_val,
                    estimated_risk_reduction=reduction,
                    instruction=instruction,
                    requires_moderator_verification=requires_mod,
                    is_benign_attestation=False,
                )
            )
            running_score = new_score

        # If still above q_low and HMAC attestation was not yet suggested, offer it if room remains.
        if (
            running_score > q_low
            and allow_hmac_attestation_step
            and not cf_att_valid
            and len(steps) < max_steps
            and self.scorer.max_benign_discount > 0.0
        ):
            cf_att_valid = True
            cf_benign_strength = 1.0
            new_score = _current_score()
            requires_hmac_step = True
            steps.append(
                RecourseStep(
                    feature=BENIGN_DISCOUNT_KEY,
                    current_value=0.0,
                    target_value=1.0,
                    estimated_risk_reduction=max(0.0, running_score - new_score),
                    instruction=(
                        "Obtain moderator HMAC-attested institutional link "
                        "(verified via AttestationGuard) to activate the capped benign-link discount"
                    ),
                    requires_moderator_verification=True,
                    is_benign_attestation=True,
                )
            )
            running_score = new_score

        projected_decision, _ = self.triage.route(running_score, script=report.script)

        return RecoursePlan(
            current_decision=report.triage_decision,
            target_decision=TriageDecision.AUTO_APPROVE,
            projected_decision=projected_decision,
            current_risk_score=report.risk_score,
            projected_risk_score=running_score,
            target_threshold=q_low,
            script=report.script,
            steps=tuple(steps),
            counterfactual_features=cf_features,
            requires_hmac_attestation=requires_hmac_step,
            achieved_target=(projected_decision == TriageDecision.AUTO_APPROVE),
        )


__all__ = [
    "BENIGN_DISCOUNT_KEY",
    "AttributionReport",
    "CounterfactualRecourseGenerator",
    "FeatureAttribution",
    "MonotonicAttributionEngine",
    "RecoursePlan",
    "RecourseStep",
]
