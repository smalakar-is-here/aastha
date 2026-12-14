# Project AASTHA v0.2.0 — HMAC-SHA256 Benign-Link Attestation Protocol

**Protocol Version:** `AASTHA-BENIGN-LINK-V2` (Project AASTHA `v0.2.0`)  
**Team:** UIU CSE Software Engineering Lab, Group 7 (Team Anirban)  
**Date:** 2026-12-14  
**Related Components:** `ml/src/aastha_ml/risk/monce_tri.py` (`AttestationGuard`), `integration/schemas/blockchain_attestation.schema.json`, `blockchain/contracts/AasthaMilestoneEscrow.sol`

---

## 1. Purpose & Security Guarantees

In Project AASTHA, legitimate repeat medical campaigns (e.g., multi-cycle chemotherapy or follow-up surgery for the same patient) can link to a previously verified campaign via a `same_case_consistent` edge, receiving a bounded logit discount (`<= 0.65`) in `MoNCE-Tri v3` to reduce false positives. Without cryptographic gating, attackers can inject fabricated benign links (Sybil attacks **S11**, **S12**, and **S17**) to suppress fraud risk.

This protocol enforces five fail-closed guarantees:
1. **Authenticity & Integrity:** Every benign-link discount requires a valid HMAC-SHA256 signature computed by the trusted Moderator Attestation Service.
2. **Directional Pair Binding:** Signatures bind the exact ordered pair `(campaign_id, linked_campaign_id)` and reject self-links (`campaign_id == linked_campaign_id`), preventing cross-campaign transplants (S12).
3. **Anti-Replay & Freshness:** Every scoring attestation carries a single-use 128-bit cryptographic `nonce`, a UTC `issued_at` timestamp, and a bounded `ttl_seconds` (default `900s`, max `900s`, clock-skew tolerance `±30s`), blocking replays and stale tokens (S12/S17).
4. **Zero-Downtime Key Rotation & Revocation:** Every attestation carries a `kid` (Key Identifier) resolved against a versioned key ring supporting `ACTIVE`, `GRACE_VERIFY_ONLY`, and `REVOKED` states.
5. **Immutable On-Chain Auditability (Zero PII):** Moderator-approved benign links are anchored in `AasthaMilestoneEscrow.sol` using only cryptographic hashes (`linkPairHash`, `evidenceHash`).

---

## 2. Wire Format & Canonical Serialization

### 2.1 Attestation JSON Payload (Off-Chain API `/v2/score`)

```json
{
  "campaign_id": "CMP-2026-0419",
  "linked_campaign_id": "CMP-2026-0102",
  "moderator_id": "mod-dhaka-07",
  "issued_at": "2026-12-14T12:00:00+00:00",
  "ttl_seconds": 900,
  "nonce": "9f86d081884c7d659a2feaa0c55ad015",
  "kid": "kid-2026-12-active",
  "signature_hex": "<64 lowercase hex characters>"
}
```

### 2.2 Canonical Signing Input

To eliminate JSON key-ordering or whitespace ambiguity, the HMAC-SHA256 input is the UTF-8 encoding of the pipe-delimited canonical string with an explicit domain-separation prefix:

```text
canonical_message =
  "AASTHA-BENIGN-LINK-V2" + "|" +
  kid                     + "|" +
  campaign_id             + "|" +
  linked_campaign_id      + "|" +
  moderator_id            + "|" +
  issued_at               + "|" +
  str(ttl_seconds)        + "|" +
  nonce
```

- **Field Sanitization:** None of `kid`, `campaign_id`, `linked_campaign_id`, `moderator_id`, `issued_at`, or `nonce` may contain the delimiter `|` or control characters; any violation is rejected prior to MAC computation.
- **MAC Computation:** `signature_hex = HMAC-SHA256(key_ring[kid], utf8(canonical_message)).hexdigest().lower()` (256-bit output, 64 lowercase hex characters).
- **Backward Compatibility Note:** Legacy v0.2.0 dev payloads omitting `kid`/`ttl_seconds` in `ml/src/aastha_ml/risk/monce_tri.py` use `f"{campaign_id}|{linked_campaign_id}|{moderator_id}|{issued_at}|{nonce or ''}"` under the default environment secret `AASTHA_ATTESTATION_SECRET`. Production deployments MUST enforce `AASTHA-BENIGN-LINK-V2` with `kid`, `nonce`, and `ttl_seconds`.

---

## 3. Verification Algorithm (Fail-Closed)

Upon receiving a benign-link attestation for `(expected_campaign_id, expected_linked_campaign_id)`, `AttestationGuard.verify(...)` executes the following steps in strict order. Any failure returns `(False, reason_code)` and forces `discount = 0.0`:

1. **Presence & Field Completeness:** Reject if payload is `None` or any required field is empty (`MISSING_ATTESTATION` / `INCOMPLETE_FIELDS`).
2. **Nonce Entropy Check:** Require `len(nonce) >= 16` hex characters (recommended: 32 hex chars = 128 bits from CSPRNG; reject `WEAK_OR_SHORT_NONCE`).
3. **Pair Binding & Self-Link Guard:** Reject if `campaign_id == linked_campaign_id` (`SELF_LINK_REJECTED`) or if `(campaign_id, linked_campaign_id) != (expected_campaign_id, expected_linked_campaign_id)` (`CAMPAIGN_BINDING_MISMATCH`).
4. **Key Ring Lookup:** Reject if `kid` is in `REVOKED` (`KEY_REVOKED`) or absent from `key_ring` (`UNKNOWN_KID`).
5. **Format & TTL Policy:** Require `len(signature_hex) == 64` (`MALFORMED_SIGNATURE`) and `1 <= ttl_seconds <= 900` (`INVALID_TTL`).
6. **Timestamp & Clock-Skew Check:** Parse timezone-aware ISO-8601 UTC `issued_at`. Reject if:
   - `issued_at > now + 30s` (`FUTURE_TIMESTAMP_SKEW`), or
   - `now > issued_at + ttl_seconds` (`ATTESTATION_EXPIRED`).
7. **Constant-Time MAC Verification (Before Nonce Cache Write):** Compute `expected_sig` using `key_ring[kid]` and compare via `hmac.compare_digest(expected_sig, signature_hex.lower())`. Reject on mismatch (`INVALID_HMAC_SIGNATURE`). Performing MAC verification *before* nonce insertion prevents unauthenticated DoS exhaustion of the replay cache.
8. **Single-Use Nonce Anti-Replay:** Atomically check-and-set `nonce` in Redis (`SET aastha:nonce:<nonce> 1 NX EX <ttl_seconds + 30>`). If already present, reject (`REPLAYED_NONCE`).
9. **Capped Scoring Application:** Only verified links contribute to `MoNCE-Tri v3`, and total discount is capped at `min(0.65 * max_verified_strength, 0.65)` logits regardless of how many links are attached.

---

## 4. Key Lifecycle & Zero-Downtime Rotation

| State | Signing Permitted | Verification Permitted | Typical Duration |
|---|---|---|---|
| **`ACTIVE`** | Yes (single primary `kid`) | Yes | 30 days |
| **`GRACE_VERIFY_ONLY`** | No | Yes (in-flight tokens) | 24 hours (`>> 900s` max TTL) |
| **`REVOKED`** | No | No (hard reject `KEY_REVOKED`) | Permanent audit tombstone |

### Routine Rotation Procedure (30-Day Cadence)
1. Provision a new 256-bit CSPRNG secret in KMS/Secrets Manager with identifier `kid-YYYY-MM-active`.
2. Distribute the new secret to all FastAPI ML verifiers in `GRACE_VERIFY_ONLY` mode first (readiness check).
3. Flip the Moderator Attestation Service to sign with the new `kid` and demote the prior `kid` to `GRACE_VERIFY_ONLY`.
4. After `max_ttl_sec + max_clock_skew_sec` (minimum 20 minutes; standard 24 hours), transition the prior `kid` to `REVOKED` and purge its key material from memory.

### Emergency Revocation Procedure (Suspected Key Compromise)
1. Immediately add the compromised `kid` to the `REVOKED` set across all ML replicas (propagated via config reload / Redis pub-sub within `< 5s`).
2. Promote a pre-staged standby `kid` to `ACTIVE`.
3. Audit all benign-link attestations issued under the compromised `kid` during the exposure window and cross-check against on-chain `AasthaMilestoneEscrow` records.

---

## 5. On-Chain Hash Anchoring (`AasthaMilestoneEscrow.sol`)

Off-chain HMAC attestations provide low-latency (`< 1 ms`) Sybil protection for `/v2/score`. For long-term non-repudiation and donor verifiability, every moderator-approved benign link is also anchored on Polygon PoS / Amoy via `AasthaMilestoneEscrow.sol`:

1. **Order-Independent Pair Hash (`linkPairHash`):**
   ```text
   (c1, c2)     = (min(campaign_id, linked_campaign_id), max(campaign_id, linked_campaign_id))
   linkPairHash = keccak256(abi.encodePacked(c1, "|", c2))
   ```
2. **Evidence Commitment (`evidenceHash`):**
   ```text
   evidenceHash = sha256(utf8(canonical_attestation_json_plus_moderator_notes_salt))
   ```
   No patient names, NIDs, phone numbers, or prescription images are ever written on-chain.
3. **Contract Registration & Revocation:**
   - A wallet holding `MODERATOR_ROLE` calls `registerBenignLink(linkPairHash, evidenceHash)`, storing `BenignLinkAttestation{linkPairHash, evidenceHash, moderator: msg.sender, attestedAt: block.timestamp, active: true}` in `_benignLinks[linkPairHash]`.
   - If post-approval fraud is discovered, `MODERATOR_ROLE` or `ADMIN_ROLE` revokes the link (`active = false`), immediately invalidating future renewals in the off-chain Moderator Attestation Service.
4. **Schema Alignment:** Anchored records serialize directly to the `AttestedBenignLink` definition in `integration/schemas/blockchain_attestation.schema.json`.
