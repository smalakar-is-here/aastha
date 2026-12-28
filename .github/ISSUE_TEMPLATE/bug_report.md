---
name: Bug Report
about: Report a reproducible defect in Project AASTHA (ML, Blockchain Escrow, API Contracts, or CI/CD)
title: "[BUG] "
labels: bug, triage
assignees: ""
---

## Affected Component

<!-- Check all that apply -->
- [ ] ML — MoNCE-Tri v3 Risk Triage (`ml/src/aastha_ml/risk`)
- [ ] ML — CW-ALG v3 Prescription OCR / Document AI (`ml/src/aastha_ml/document_ai`)
- [ ] ML — SNR-Gated Case Linking / NLP (`ml/src/aastha_ml/case_linking`, `nlp`)
- [ ] Blockchain — `AasthaMilestoneEscrow.sol` (`blockchain/`)
- [ ] Integration — OpenAPI / JSON Schemas / Postman (`integration/`)
- [ ] CI/CD — GitHub Actions Workflows (`.github/workflows/`)

## Bug Description

<!-- Provide a clear and concise description of the bug. -->

## Steps to Reproduce

1. Run `...`
2. Pass payload / input `...`
3. Observe error `...`

## Expected Behavior

<!-- Describe what you expected to happen. -->

## Actual Behavior

<!-- Describe what actually happened, including stack traces, HTTP status codes, or Solidity revert reasons. -->

## Safety & Parity Impact

- [ ] Causes a monotonicity inversion in risk scoring
- [ ] Causes a Bangla / Latin script parity mismatch
- [ ] Impacts Sybil attestation or escrow milestone release safety
- [ ] Breaks OpenAPI v0.2.0 or JSON Schema contract compatibility

## Environment

- **Release / Commit:** (e.g., 0.5.0, see `/health`, or commit SHA)
- **OS:** (e.g., Ubuntu 22.04, macOS, Windows WSL2)
- **Python Version:** (e.g., 3.11.x)
- **Node.js / Hardhat Version:** (e.g., Node 22.x)

## Logs or Sanitized Payload

<!-- Paste sanitized logs or minimal JSON/CLI payloads. Do NOT include real patient PII, private keys, or unpublished manuscript content. -->
```text
```
