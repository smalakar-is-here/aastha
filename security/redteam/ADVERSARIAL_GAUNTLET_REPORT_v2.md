# Project AASTHA — Adaptive Adversarial Red-Team Gauntlet v2 Report

- **Date:** 2026-12-14
- **Target Stack:** Live `v0.2.0` + `v0.3.0` ML modules under `ml/src/aastha_ml/` (`MonceTriScorer`, `AttestationGuard`, `MondrianConformalTriage`, `ConfusionWeightedLexiconGate`, `apply_snr_gate`, `evaluate_snr_gate`)
- **Executable Suite:** `security/redteam/adaptive_evasion_gauntlet_v2.py`
- **Final Verdict:** `ADAPTIVE_GAUNTLET_V2_PASS 6/6`

## Summary Matrix

| Vector | Attack Scenario | Target Module(s) | Defense Mechanism | Verified Pass Criteria & Live Result | Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **V1** | Sybil feature-stuffing (`benign_link_strength=1.0` with missing, forged 64-hex, or wrong-key HMAC) | `AttestationGuard`, `MonceTriScorer` | Constant-time `hmac.compare_digest` SHA-256 verification; benign discount gated on valid signature and capped at `MAX_BENIGN_DISCOUNT=0.65` in logit space | Missing/forged/wrong-key discounts = `0.0` (risk `0.999970` unchanged); valid moderator attestation caps discount at `0.65` (`risk=0.999942`, still `high_concern`) | **PASS** |
| **V2** | Nonce & campaign-ID cross-replay (valid HMAC minted for `CMP-A` replayed on `CMP-B` or with mutated nonce) | `AttestationGuard`, `MonceTriScorer` | Canonical HMAC transcript binds `campaign_id\|linked_campaign_id\|moderator_id\|issued_at\|nonce`; `expected_campaign_id` equality check | `CMP-A` valid (`True`); `CMP-B` direct replay (`False`), `campaign_id` tamper (`False`), nonce tamper (`False`), applied discount = `0.00` | **PASS** |
| **V3** | Payment-redirect SNR boundary probe (`0.9939` vs `0.9940`) | `aastha_ml.case_linking.matcher` (`apply_snr_gate`, `evaluate_snr_gate`) | Hard SNR gate `PAYMENT_REDIRECT_MIN_PROB = 0.994` on `payment_redirect` edges | `0.9939` pruned (`snr_gate_pruned_payment_redirect(0.9939 < 0.9940)`); `0.9940` accepted; 5/5 sub-threshold probes pruned, 4/4 at/above accepted; non-redirect `document_reuse` (`0.96`) unaffected | **PASS** |
| **V4** | Zero-width Unicode & homoglyph OCR injection (`N\u200bapa`, `N\u200b\u200b\u200bapa`, `???`, Cyrillic `N\u0430p\u0430`) | `ConfusionWeightedLexiconGate` (CW-ALG v3) | Readability alpha-ratio filter (`< 0.40`), confusion-weighted normalized edit distance, OOV abstention (`> 0.42`), and canonical lexicon resolution | `N\u200bapa` canonically sanitized to clean ASCII `Napa` (`AUTO_ACCEPT_RX`); `???` -> `REJECT_UNREADABLE`; heavy zero-width stuffing and Cyrillic homoglyph -> `PHARMACIST_REVIEW` (`oov_abstained=True`, `resolved_text=None`) | **PASS** |
| **V5** | Gradient-free monotonicity hill-climbing (2,000 trials x 5 adaptive steps x 4 candidates = 40,000 probes) | `MonceTriScorer`, `MondrianConformalTriage` | Non-negative feature weights (`w_i >= 0`), strictly non-decreasing convex activation `_phi(x) = x + 0.15*x^2` on `[0, 1]`, and order-preserving sigmoid + triage thresholds | `0` risk drops (`min_delta_risk = +0.000000`) and `0` HITL triage downgrades across all 2,000 trials (40,000 adversarial probes, including unrecognized extra features) | **PASS** |
| **V6** | Conformal script-spoofing & Bangla/Latin calibration check | `MondrianConformalTriage` (`alpha=0.03`) | Script-stratified split-conformal thresholds (`bangla` vs `latin`) with safe default fallback of unknown/spoofed script tags to the stricter `bangla` stratum | Default ordering valid (`bangla (0.18, 0.72)` <= `latin (0.20, 0.74)`); 6/6 spoofed/unknown tags fall back to `bangla`; calibrated strata maintain target error control (`bangla q=(0.304, 0.642) fnr=0.030 fpr=0.036`; `latin q=(0.380, 0.625) fnr=0.032 fpr=0.022`); spoofed high-risk fraud (`0.85` claiming `latin`) -> `AUTO_FLAG` | **PASS** |

## Reproduction

```bash
python3 security/redteam/adaptive_evasion_gauntlet_v2.py
```

Expected exit code: `0` with final line `ADAPTIVE_GAUNTLET_V2_PASS 6/6`.
