## Summary

<!-- Describe what this pull request changes and why it is needed for Project AASTHA v0.2.0. -->

## Related Issue

- Closes #

## Type of Change

- [ ] Feature (`ml/`, `blockchain/`, or `integration/`)
- [ ] Bug fix
- [ ] API contract / JSON Schema update
- [ ] CI/CD or repository governance update
- [ ] Documentation update

## Project AASTHA v0.2.0 Verification Checklist

### 1. Monotonicity (MoNCE-Tri v3)
- [ ] Verified monotonic non-decreasing risk score constraints hold across all modified features and thresholds.
- [ ] `pytest ml/tests/test_v020_sota_engine.py` passes locally with zero monotonicity inversions under fuzz testing.
- [ ] Any calibration or feature-weight updates are reflected in `ml/model_cards/risk-scorer.md`.

### 2. Bangla / Latin Parity (CW-ALG v3 & NLP)
- [ ] Tested prescription OCR, drug/dosage normalization, and case-linking parity across Bengali Unicode script, transliterated Banglish/Latin text, and English medical terms.
- [ ] Verified no regression in Bangla vs. Latin extraction accuracy, normalization, or confidence-gating behavior.
- [ ] Confirmed UTF-8 normalization and non-ASCII edge cases are covered by unit tests.

### 3. Sybil Attestation & Escrow Safety (`AasthaMilestoneEscrow.sol`)
- [ ] Verified Sybil-resistance checks, role-based access control, attestation hash integrity, and replay/nonce protection on milestone disbursement paths.
- [ ] `npm run compile` and `npm test` pass in `blockchain/` on Node 20 without unexpected gas regressions.
- [ ] Confirmed `integration/schemas/blockchain_attestation.schema.json` stays in sync with on-chain event and struct payloads.

### 4. Contracts, Linting & Repository Hygiene
- [ ] `integration/api-contracts/openapi-v0.2.0.yaml`, `integration/schemas/*.schema.json`, and `integration/api-contracts/aastha_v0.2.0_postman_collection.json` validate cleanly.
- [ ] `ruff check` and `flake8` pass with zero errors.
- [ ] Confirmed **zero** unpublished papers, manuscript drafts, private datasets, or secrets are included in this PR.

## Test Evidence

<!-- Paste relevant pytest, Hardhat, or schema validation output here. -->
