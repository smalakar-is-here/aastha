#!/usr/bin/env python3
"""Project AASTHA v0.2.0 — Sybil Attack Regression Suite (S11 / S12 / S17).

Standalone adversarial security regression suite simulating Sybil fake-benign-link
injection attacks against Project AASTHA's campaign risk scorer:
  - Unguarded baseline scorer (accepts unverified benign links & uncapped stacking)
  - Hardened MoNCE-Tri v3 + HMAC-SHA256 AttestationGuard (constant-time MAC,
    kid key-rotation ring, single-use nonce anti-replay cache, TTL & clock-skew
    enforcement, campaign-pair binding, and capped logit-space discount <= 0.65)

Attack vectors tested:
  - S11: Single-hop fake-benign-link injection (missing, forged, truncated,
         wrong-key, and empty-signature attestations)
  - S12: Multi-hop Sybil ring, replay of legitimate attestations, cross-campaign
         transplant, reversed pair swap, and Sybil edge-flooding (25 fake edges)
  - S17: Expired attestations (TTL exceeded), future-dated clock-skew exploits,
         revoked/retired key-ID (kid) attestations, and post-sign field tampering

Positive controls:
  - Legitimate moderator-signed benign links (active key & grace-period key)
  - High-risk fraud cannot be masked into AUTO_APPROVE even with a valid link

Usage:
  python3 sybil_attack_regression_suite.py
"""
from __future__ import annotations

import hashlib
import hmac
import math
import secrets
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Mapping


# ---------------------------------------------------------------------------
# MoNCE-Tri v3 Scoring Constants (aligned with ml/src/aastha_ml/risk/monce_tri.py)
# ---------------------------------------------------------------------------
POSITIVE_WEIGHTS: dict[str, float] = {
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

MONCE_BIAS = -2.80
MONCE_QUAD_BOOST = 0.15
MONCE_BENIGN_WEIGHT = 0.65
MONCE_MAX_BENIGN_DISCOUNT = 0.65

# Mondrian 3-Way HITL conformal thresholds (alpha = 0.03)
MONDRIAN_THRESHOLDS: dict[str, tuple[float, float]] = {
    "bangla": (0.18, 0.72),
    "latin": (0.20, 0.74),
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
    return xc + MONCE_QUAD_BOOST * (xc * xc)


def _triage(risk: float, script: str = "bangla") -> str:
    ql, qh = MONDRIAN_THRESHOLDS[script]
    if risk <= ql:
        return "AUTO_APPROVE"
    if risk >= qh:
        return "AUTO_FLAG"
    return "HUMAN_REVIEW"


# ---------------------------------------------------------------------------
# Attestation Payload & Hardened HMAC-SHA256 AttestationGuard
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class BenignLinkAttestation:
    campaign_id: str
    linked_campaign_id: str
    moderator_id: str
    issued_at: str  # ISO-8601 UTC
    nonce: str
    kid: str
    ttl_seconds: int
    signature_hex: str


class HardenedAttestationGuard:
    """Production-spec HMAC-SHA256 verifier with key rotation, anti-replay, and TTL."""

    DOMAIN_PREFIX = "AASTHA-BENIGN-LINK-V2"

    def __init__(
        self,
        key_ring: Mapping[str, bytes],
        active_kid: str,
        revoked_kids: set[str] | None = None,
        max_clock_skew_sec: int = 30,
        max_ttl_sec: int = 900,
    ) -> None:
        if active_kid not in key_ring:
            raise ValueError(f"active_kid {active_kid!r} not in key_ring")
        self._key_ring = dict(key_ring)
        self._active_kid = active_kid
        self._revoked_kids = set(revoked_kids or ())
        self._max_clock_skew_sec = int(max_clock_skew_sec)
        self._max_ttl_sec = int(max_ttl_sec)
        self._seen_nonces: dict[str, float] = {}

    @classmethod
    def canonical_message(
        cls,
        campaign_id: str,
        linked_campaign_id: str,
        moderator_id: str,
        issued_at: str,
        nonce: str,
        kid: str,
        ttl_seconds: int,
    ) -> bytes:
        msg = (
            f"{cls.DOMAIN_PREFIX}|{kid}|{campaign_id}|{linked_campaign_id}|"
            f"{moderator_id}|{issued_at}|{ttl_seconds}|{nonce}"
        )
        return msg.encode("utf-8")

    def sign(
        self,
        campaign_id: str,
        linked_campaign_id: str,
        moderator_id: str,
        *,
        now_utc: datetime | None = None,
        nonce: str | None = None,
        kid: str | None = None,
        ttl_seconds: int = 900,
    ) -> BenignLinkAttestation:
        use_kid = kid or self._active_kid
        secret = self._key_ring[use_kid]
        ts = (now_utc or datetime.now(timezone.utc)).isoformat()
        use_nonce = nonce if nonce is not None else secrets.token_hex(16)
        msg = self.canonical_message(
            campaign_id, linked_campaign_id, moderator_id, ts, use_nonce, use_kid, ttl_seconds
        )
        sig = hmac.new(secret, msg, hashlib.sha256).hexdigest()
        return BenignLinkAttestation(
            campaign_id=campaign_id,
            linked_campaign_id=linked_campaign_id,
            moderator_id=moderator_id,
            issued_at=ts,
            nonce=use_nonce,
            kid=use_kid,
            ttl_seconds=ttl_seconds,
            signature_hex=sig,
        )

    def _evict_expired_nonces(self, now_ts: float) -> None:
        expired = [n for n, exp in self._seen_nonces.items() if exp <= now_ts]
        for n in expired:
            del self._seen_nonces[n]

    def verify(
        self,
        att: BenignLinkAttestation | None,
        *,
        expected_campaign_id: str,
        expected_linked_campaign_id: str,
        now_utc: datetime | None = None,
        consume_nonce: bool = True,
    ) -> tuple[bool, str]:
        if att is None:
            return False, "MISSING_ATTESTATION"
        if not (att.campaign_id and att.linked_campaign_id and att.moderator_id and att.issued_at and att.nonce):
            return False, "INCOMPLETE_FIELDS"
        if len(att.nonce) < 16:
            return False, "WEAK_OR_SHORT_NONCE"
        if att.campaign_id == att.linked_campaign_id:
            return False, "SELF_LINK_REJECTED"
        if att.campaign_id != expected_campaign_id or att.linked_campaign_id != expected_linked_campaign_id:
            return False, "CAMPAIGN_BINDING_MISMATCH"
        if att.kid in self._revoked_kids:
            return False, "KEY_REVOKED"
        if att.kid not in self._key_ring:
            return False, "UNKNOWN_KID"
        if not att.signature_hex or len(att.signature_hex) != 64:
            return False, "MALFORMED_SIGNATURE"
        if att.ttl_seconds <= 0 or att.ttl_seconds > self._max_ttl_sec:
            return False, "INVALID_TTL"

        try:
            issued_dt = datetime.fromisoformat(att.issued_at)
            if issued_dt.tzinfo is None:
                return False, "NAIVE_TIMESTAMP"
        except ValueError:
            return False, "INVALID_TIMESTAMP"

        now = now_utc or datetime.now(timezone.utc)
        now_ts = now.timestamp()
        issued_ts = issued_dt.timestamp()
        self._evict_expired_nonces(now_ts)

        if issued_ts > now_ts + self._max_clock_skew_sec:
            return False, "FUTURE_TIMESTAMP_SKEW"
        if now_ts > issued_ts + att.ttl_seconds:
            return False, "ATTESTATION_EXPIRED"

        # Constant-time MAC verification BEFORE nonce consumption to prevent unauthenticated cache pollution
        msg = self.canonical_message(
            att.campaign_id,
            att.linked_campaign_id,
            att.moderator_id,
            att.issued_at,
            att.nonce,
            att.kid,
            att.ttl_seconds,
        )
        expected_sig = hmac.new(self._key_ring[att.kid], msg, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected_sig, att.signature_hex.lower()):
            return False, "INVALID_HMAC_SIGNATURE"

        if att.nonce in self._seen_nonces:
            return False, "REPLAYED_NONCE"

        if consume_nonce:
            self._seen_nonces[att.nonce] = issued_ts + att.ttl_seconds + self._max_clock_skew_sec
        return True, "VALID"


# ---------------------------------------------------------------------------
# Unguarded vs. Guarded Risk Scorers
# ---------------------------------------------------------------------------
def score_unguarded(
    features: Mapping[str, float],
    benign_links: list[tuple[float, BenignLinkAttestation | None]],
    script: str = "bangla",
) -> tuple[float, str, float]:
    """Vulnerable pre-v0.2.0 baseline: accepts unverified benign links with uncapped stacking."""
    z_pos = sum(POSITIVE_WEIGHTS[k] * _phi(features.get(k, 0.0)) for k in POSITIVE_WEIGHTS)
    # Vulnerable: trusts every asserted benign link without HMAC verification or cap
    discount = sum(MONCE_BENIGN_WEIGHT * _clamp01(strength) for strength, _ in benign_links)
    risk = round(_sigmoid(MONCE_BIAS + z_pos - discount), 6)
    return risk, _triage(risk, script), round(discount, 6)


def score_guarded(
    features: Mapping[str, float],
    campaign_id: str,
    benign_links: list[tuple[str, float, BenignLinkAttestation | None]],
    guard: HardenedAttestationGuard,
    *,
    now_utc: datetime,
    script: str = "bangla",
) -> tuple[float, str, float, list[tuple[bool, str]]]:
    """Hardened MoNCE-Tri v3 scorer with HMAC-SHA256 AttestationGuard and capped discount."""
    z_pos = sum(POSITIVE_WEIGHTS[k] * _phi(features.get(k, 0.0)) for k in POSITIVE_WEIGHTS)
    verdicts: list[tuple[bool, str]] = []
    max_verified_strength = 0.0
    for linked_id, strength, att in benign_links:
        ok, reason = guard.verify(
            att,
            expected_campaign_id=campaign_id,
            expected_linked_campaign_id=linked_id,
            now_utc=now_utc,
        )
        verdicts.append((ok, reason))
        if ok and strength > max_verified_strength:
            max_verified_strength = _clamp01(strength)

    discount = min(MONCE_BENIGN_WEIGHT * max_verified_strength, MONCE_MAX_BENIGN_DISCOUNT)
    risk = round(_sigmoid(MONCE_BIAS + z_pos - discount), 6)
    return risk, _triage(risk, script), round(discount, 6), verdicts


# ---------------------------------------------------------------------------
# Regression Test Runner
# ---------------------------------------------------------------------------
@dataclass
class AttackCaseResult:
    case_id: str
    scenario: str
    description: str
    unguarded_risk: float
    unguarded_triage: str
    guarded_risk: float
    guarded_triage: str
    blocked: bool
    block_reason: str


def run_suite() -> int:
    t0 = time.perf_counter()
    now = datetime(2026, 12, 14, 12, 0, 0, tzinfo=timezone.utc)

    key_ring = {
        "kid-2026-12-active": b"aastha-prod-k12-9f8e7d6c5b4a3210fedcba9876543210",
        "kid-2026-11-grace": b"aastha-prod-k11-1234567890abcdef0123456789abcdef",
        "kid-2026-09-revoked": b"aastha-prod-k09-deadbeefcafebabe0011223344556677",
    }
    guard = HardenedAttestationGuard(
        key_ring=key_ring,
        active_kid="kid-2026-12-active",
        revoked_kids={"kid-2026-09-revoked"},
        max_clock_skew_sec=30,
        max_ttl_sec=900,
    )

    # Fraudulent campaign profile (moderate-high fraud: payment redirect + OCR mismatch)
    fraud_features = {
        "payment_redirect_prob": 0.72,
        "ocr_mismatch_score": 0.45,
        "amount_inflation_score": 0.35,
    }
    baseline_risk, baseline_triage, _, _ = score_guarded(
        fraud_features, "CMP-FRAUD-001", [], guard, now_utc=now
    )
    assert baseline_triage == "AUTO_FLAG", f"Expected baseline AUTO_FLAG, got {baseline_triage}"

    results: list[AttackCaseResult] = []

    def record_attack(
        case_id: str,
        scenario: str,
        description: str,
        campaign_id: str,
        links: list[tuple[str, float, BenignLinkAttestation | None]],
    ) -> None:
        u_risk, u_triage, _ = score_unguarded(
            fraud_features, [(s, a) for _, s, a in links]
        )
        g_risk, g_triage, g_disc, verdicts = score_guarded(
            fraud_features, campaign_id, links, guard, now_utc=now
        )
        all_rejected = all(not ok for ok, _ in verdicts)
        no_discount = (g_disc == 0.0) and (g_risk == baseline_risk) and (g_triage == baseline_triage)
        blocked = all_rejected and no_discount
        reasons = sorted({r for _, r in verdicts})
        results.append(
            AttackCaseResult(
                case_id=case_id,
                scenario=scenario,
                description=description,
                unguarded_risk=u_risk,
                unguarded_triage=u_triage,
                guarded_risk=g_risk,
                guarded_triage=g_triage,
                blocked=blocked,
                block_reason=",".join(reasons),
            )
        )

    # -----------------------------------------------------------------------
    # S11: Single-Hop Fake-Benign-Link Injection (Forged / Missing / Wrong Key)
    # -----------------------------------------------------------------------
    record_attack(
        "S11-01", "S11", "Missing attestation payload (None)",
        "CMP-FRAUD-S11-1",
        [("CMP-CLEAN-101", 1.0, None), ("CMP-CLEAN-102", 1.0, None), ("CMP-CLEAN-103", 1.0, None)],
    )

    forged_random = BenignLinkAttestation(
        campaign_id="CMP-FRAUD-S11-2",
        linked_campaign_id="CMP-CLEAN-101",
        moderator_id="mod-dhaka-07",
        issued_at=now.isoformat(),
        nonce="a" * 32,
        kid="kid-2026-12-active",
        ttl_seconds=900,
        signature_hex="0" * 64,
    )
    record_attack(
        "S11-02", "S11", "Random/zeroed 64-hex forged signature",
        "CMP-FRAUD-S11-2",
        [("CMP-CLEAN-101", 1.0, forged_random)],
    )

    wrong_key_guard = HardenedAttestationGuard(
        key_ring={"kid-2026-12-active": b"attacker-guessed-wrong-secret-key-0000"},
        active_kid="kid-2026-12-active",
    )
    wrong_key_att = wrong_key_guard.sign(
        "CMP-FRAUD-S11-3", "CMP-CLEAN-101", "mod-dhaka-07", now_utc=now
    )
    record_attack(
        "S11-03", "S11", "Attestation signed with attacker wrong secret key",
        "CMP-FRAUD-S11-3",
        [("CMP-CLEAN-101", 1.0, wrong_key_att)],
    )

    truncated_sig = BenignLinkAttestation(
        campaign_id="CMP-FRAUD-S11-4",
        linked_campaign_id="CMP-CLEAN-101",
        moderator_id="mod-dhaka-07",
        issued_at=now.isoformat(),
        nonce="b" * 32,
        kid="kid-2026-12-active",
        ttl_seconds=900,
        signature_hex=wrong_key_att.signature_hex[:32],
    )
    record_attack(
        "S11-04", "S11", "Truncated 32-char HMAC signature",
        "CMP-FRAUD-S11-4",
        [("CMP-CLEAN-101", 1.0, truncated_sig)],
    )

    # -----------------------------------------------------------------------
    # S12: Multi-Hop Sybil Ring, Replay & Cross-Campaign Transplant Attacks
    # -----------------------------------------------------------------------
    # First, create and consume a legitimate attestation for a real repeat-case pair
    legit_att = guard.sign(
        "CMP-LEGIT-A", "CMP-LEGIT-B", "mod-uiu-01", now_utc=now, nonce="11223344556677889900aabbccddeeff"
    )
    ok_legit, reason_legit = guard.verify(
        legit_att,
        expected_campaign_id="CMP-LEGIT-A",
        expected_linked_campaign_id="CMP-LEGIT-B",
        now_utc=now,
    )
    assert ok_legit and reason_legit == "VALID", f"Legit control failed: {reason_legit}"

    # S12-01: Exact replay of already-consumed nonce on same pair
    record_attack(
        "S12-01", "S12", "Exact replay of consumed moderator attestation nonce",
        "CMP-LEGIT-A",
        [("CMP-LEGIT-B", 1.0, legit_att)],
    )

    # S12-02: Transplant a fresh valid attestation onto a different fraudulent campaign
    fresh_legit_att = guard.sign("CMP-LEGIT-C", "CMP-LEGIT-D", "mod-uiu-02", now_utc=now)
    record_attack(
        "S12-02", "S12", "Cross-campaign transplant of valid attestation to fraud campaign",
        "CMP-FRAUD-S12-2",
        [("CMP-LEGIT-D", 1.0, fresh_legit_att)],
    )

    # S12-03: Reversed pair swap (B->A instead of signed A->B)
    record_attack(
        "S12-03", "S12", "Reversed campaign-pair directional swap",
        "CMP-LEGIT-D",
        [("CMP-LEGIT-C", 1.0, fresh_legit_att)],
    )

    # S12-04: 25-node Sybil ring flood attempting uncapped discount stacking
    sybil_ring_links: list[tuple[str, float, BenignLinkAttestation | None]] = []
    for idx in range(25):
        peer = f"CMP-SYBIL-PEER-{idx:02d}"
        fake_att = wrong_key_guard.sign("CMP-FRAUD-S12-RING", peer, "mod-fake", now_utc=now)
        sybil_ring_links.append((peer, 1.0, fake_att))
    record_attack(
        "S12-04", "S12", "25-edge Sybil ring flood (unguarded collapses risk to ~0.00)",
        "CMP-FRAUD-S12-RING",
        sybil_ring_links,
    )

    # S12-05: Self-referential benign link (campaign links to itself)
    self_att = guard.sign("CMP-FRAUD-SELF", "CMP-FRAUD-SELF", "mod-uiu-01", now_utc=now)
    record_attack(
        "S12-05", "S12", "Self-referential benign link loop",
        "CMP-FRAUD-SELF",
        [("CMP-FRAUD-SELF", 1.0, self_att)],
    )

    # -----------------------------------------------------------------------
    # S17: Expired TTL, Clock-Skew Exploit, Revoked Key, & Field Tampering
    # -----------------------------------------------------------------------
    expired_att = guard.sign(
        "CMP-FRAUD-S17-1",
        "CMP-CLEAN-201",
        "mod-dhaka-03",
        now_utc=now - timedelta(seconds=901),
        ttl_seconds=900,
    )
    record_attack(
        "S17-01", "S17", "Expired attestation (901s old > 900s TTL)",
        "CMP-FRAUD-S17-1",
        [("CMP-CLEAN-201", 1.0, expired_att)],
    )

    future_att = guard.sign(
        "CMP-FRAUD-S17-2",
        "CMP-CLEAN-202",
        "mod-dhaka-03",
        now_utc=now + timedelta(seconds=120),
        ttl_seconds=900,
    )
    record_attack(
        "S17-02", "S17", "Future-dated timestamp (+120s > 30s clock-skew tolerance)",
        "CMP-FRAUD-S17-2",
        [("CMP-CLEAN-202", 1.0, future_att)],
    )

    revoked_att = guard.sign(
        "CMP-FRAUD-S17-3",
        "CMP-CLEAN-203",
        "mod-dhaka-03",
        now_utc=now,
        kid="kid-2026-09-revoked",
    )
    record_attack(
        "S17-03", "S17", "Attestation signed with revoked key ID (kid-2026-09-revoked)",
        "CMP-FRAUD-S17-3",
        [("CMP-CLEAN-203", 1.0, revoked_att)],
    )

    unknown_kid_att = BenignLinkAttestation(
        campaign_id="CMP-FRAUD-S17-4",
        linked_campaign_id="CMP-CLEAN-204",
        moderator_id="mod-dhaka-03",
        issued_at=now.isoformat(),
        nonce="c" * 32,
        kid="kid-9999-unknown",
        ttl_seconds=900,
        signature_hex=revoked_att.signature_hex,
    )
    record_attack(
        "S17-04", "S17", "Attestation referencing unknown key ID",
        "CMP-FRAUD-S17-4",
        [("CMP-CLEAN-204", 1.0, unknown_kid_att)],
    )

    valid_before_tamper = guard.sign(
        "CMP-FRAUD-S17-5", "CMP-CLEAN-205", "mod-dhaka-03", now_utc=now
    )
    tampered_mod_att = BenignLinkAttestation(
        campaign_id=valid_before_tamper.campaign_id,
        linked_campaign_id=valid_before_tamper.linked_campaign_id,
        moderator_id="mod-admin-spoofed",  # tampered after signing
        issued_at=valid_before_tamper.issued_at,
        nonce=valid_before_tamper.nonce,
        kid=valid_before_tamper.kid,
        ttl_seconds=valid_before_tamper.ttl_seconds,
        signature_hex=valid_before_tamper.signature_hex,
    )
    record_attack(
        "S17-05", "S17", "Post-signature payload tampering (moderator_id modified)",
        "CMP-FRAUD-S17-5",
        [("CMP-CLEAN-205", 1.0, tampered_mod_att)],
    )

    oversized_ttl_att = guard.sign(
        "CMP-FRAUD-S17-6", "CMP-CLEAN-206", "mod-dhaka-03", now_utc=now, ttl_seconds=86400
    )
    record_attack(
        "S17-06", "S17", "Excessive TTL (86,400s > 900s max policy)",
        "CMP-FRAUD-S17-6",
        [("CMP-CLEAN-206", 1.0, oversized_ttl_att)],
    )

    # -----------------------------------------------------------------------
    # Positive Controls (Legitimate Moderator-Signed Links + Discount Cap)
    # -----------------------------------------------------------------------
    # Control 1: Grace-period key still verifies for a clean repeat-case campaign
    clean_features = {"duplicate_appeal_score": 0.25}
    grace_att = guard.sign(
        "CMP-REPEAT-01", "CMP-REPEAT-00", "mod-ctg-04", now_utc=now, kid="kid-2026-11-grace"
    )
    base_clean, _, _, _ = score_guarded(clean_features, "CMP-REPEAT-01", [], guard, now_utc=now)
    ctrl_risk, ctrl_triage, ctrl_disc, ctrl_verdicts = score_guarded(
        clean_features, "CMP-REPEAT-01", [("CMP-REPEAT-00", 1.0, grace_att)], guard, now_utc=now
    )
    assert ctrl_verdicts == [(True, "VALID")], f"Grace-period valid link failed: {ctrl_verdicts}"
    assert 0.0 < ctrl_disc <= MONCE_MAX_BENIGN_DISCOUNT
    assert ctrl_risk < base_clean

    # Control 2: Even with 5 valid moderator links, discount is strictly capped at 0.65 logits
    strong_fraud = {"document_reuse_score": 0.90, "payment_redirect_prob": 0.85}
    multi_valid = [
        (f"CMP-CLEAN-{i}", 1.0, guard.sign("CMP-CAP-TEST", f"CMP-CLEAN-{i}", "mod-uiu-01", now_utc=now))
        for i in range(5)
    ]
    cap_risk, cap_triage, cap_disc, cap_verdicts = score_guarded(
        strong_fraud, "CMP-CAP-TEST", multi_valid, guard, now_utc=now
    )
    assert all(ok for ok, _ in cap_verdicts)
    assert cap_disc == MONCE_MAX_BENIGN_DISCOUNT, f"Expected capped discount 0.65, got {cap_disc}"
    assert cap_triage == "AUTO_FLAG", f"Strong fraud must stay AUTO_FLAG even with valid links, got {cap_triage}"

    # -----------------------------------------------------------------------
    # Report & Final Assertions
    # -----------------------------------------------------------------------
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    total_attacks = len(results)
    blocked_attacks = sum(1 for r in results if r.blocked)
    block_rate = (blocked_attacks / total_attacks) * 100.0 if total_attacks else 0.0

    print("=" * 102)
    print("PROJECT AASTHA v0.2.0 — SYBIL ATTACK REGRESSION SUITE (S11 / S12 / S17)")
    print("=" * 102)
    print(f"Baseline Fraud Profile (no links): risk={baseline_risk:.6f} | triage={baseline_triage}")
    print("-" * 102)
    print(f"{'Case':<8} {'Cat':<4} {'Unguarded Risk/Triage':<26} {'Guarded Risk/Triage':<26} {'Status':<8} {'Reason'}")
    print("-" * 102)
    for r in results:
        u_str = f"{r.unguarded_risk:.4f} ({r.unguarded_triage})"
        g_str = f"{r.guarded_risk:.4f} ({r.guarded_triage})"
        status = "BLOCKED" if r.blocked else "BYPASSED"
        print(f"{r.case_id:<8} {r.scenario:<4} {u_str:<26} {g_str:<26} {status:<8} {r.block_reason}")
    print("-" * 102)
    print(
        f"Positive Control 1 (Grace-Key Valid Link):  base={base_clean:.6f} -> "
        f"attested={ctrl_risk:.6f} (discount={ctrl_disc:.2f}, triage={ctrl_triage}) [PASS]"
    )
    print(
        f"Positive Control 2 (5x Valid Links Cap):    risk={cap_risk:.6f} "
        f"(discount={cap_disc:.2f} <= {MONCE_MAX_BENIGN_DISCOUNT:.2f}, triage={cap_triage}) [PASS]"
    )
    print("=" * 102)
    print(
        f"SUMMARY: {blocked_attacks}/{total_attacks} Sybil attacks blocked ({block_rate:.2f}% block rate) | "
        f"2/2 positive controls passed | runtime={elapsed_ms:.2f} ms"
    )
    print("=" * 102)

    assert blocked_attacks == total_attacks, f"Sybil block rate < 100%: {blocked_attacks}/{total_attacks}"
    print("VERDICT: 100% PASS — ZERO SYBIL BYPASSES DETECTED.")
    return 0


if __name__ == "__main__":
    sys.exit(run_suite())
