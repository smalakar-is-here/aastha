# Live Demo Runbook — UIU CSE Software Engineering Lab Progress Update (Dec 15, 2026)

> **Notice, 26 December 2026.** The accuracy, automation and loss values in this document are superseded. They came from a benchmark that leaked the answer, from rules tuned on the test words, or from a simulation built on them. Do not quote them. Current values: [docs/CORRECTIONS_2026-12-26.md](../CORRECTIONS_2026-12-26.md).

## 5-Minute Live Demo Script

### Minute 0:00–1:00 — GitHub Release `v0.2.0` & Repo Structure
- Show `https://github.com/smalakar-is-here/aastha` Release `v0.2.0` (`v0.1.0 -> v0.2.0` delta).
- Highlight newly populated `integration/api-contracts/openapi-v0.2.0.yaml`, `integration/schemas/`, `blockchain/contracts/AasthaMilestoneEscrow.sol`, `backend/spring-boot-gateway/`, `frontend/web-portal/`, and `mobile/flutter-client/`.

### Minute 1:00–2:30 — Interactive Live Dashboard (`AASTHA_v0.2.0_Live_Dashboard.html`)
1. **MoNCE-Tri v3 Tab:** Slide `payment_redirect` and `image_reuse` up -> watch risk score increase monotonically (`0 / 100,000` violations) and route from `AUTO_APPROVE` -> `HUMAN_REVIEW` -> `AUTO_FLAG`.
2. **Sybil Attack Toggle:** Toggle an *Unattested Forged Benign Link* -> show `AttestationGuard` blocking the discount; toggle *HMAC-Signed Moderator Link* -> show controlled discount.
3. **CW-ALG v3 Tab:** Test `Napa Extr` -> `Napa Extra` (`AUTO_ACCEPT_RX`) vs `XyzUnknown99` -> `OOV ABSTAIN / PHARMACIST_REVIEW`.

### Minute 2:30–3:30 — Live Terminal Verification (`pytest` & Red-Team)
- Run `pytest ml/tests/test_v020_sota_engine.py -v` showing 100% pass across monotonicity, Sybil defense, CW-ALG, and Matcher SNR gate.

### Minute 3:30–4:30 — Blockchain Escrow & OpenAPI
- Show `AasthaMilestoneEscrow.sol` (`releaseMilestone`, `registerAttestedBenignLink`, `claimRefund`) and surge economics (`BDT 0.54–0.67/campaign` on Polygon PoS, `97.32%` fraud loss prevented).

### Minute 4:30–5:00 — Progress Deck & Q&A
- Show `AASTHA_v0.2.0_Progress_Update_Deck.pptx` closing roadmap.

## Top Examiner Q&As
1. **Why monotonic constraints instead of standard XGBoost/LightGBM?** Unconstrained LightGBM had `20,405 / 100,000` monotonicity violations where adding fraud evidence lowered risk; `MoNCE-Tri v3` achieves `0 / 100,000`.
2. **How do you prevent Sybil benign-link gaming?** `AttestationGuard` requires an HMAC-SHA256 moderator signature + on-chain registry anchor; unattested links grant zero discount.
3. **Why not let TrOCR auto-guess every medicine name?** OOV guessing risks dangerous clinical substitutions; `CW-ALG v3` abstains (`PHARMACIST_REVIEW`) at `6.5%` OOV corruption and hits `77.48%` Exact at `80%` coverage.
4. **How fast is case-linking in production?** `Single_T20` + `MonoLogReg` with `payment_redirect >= 0.994` SNR gate runs in `0.0644 ms` p50 (`471.72x` faster than `30.38 ms`).
5. **What happens during a 1,000/day disaster flood surge?** Mondrian $\alpha=3\%$ automates `86.6%` of cases and cuts 10-analyst queue wait from `113.55h` to `0.05h`.
