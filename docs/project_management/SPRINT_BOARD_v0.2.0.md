# Project AASTHA Sprint Board (`v0.2.0`)

> **Notice, 26 December 2026.** The accuracy, automation and loss values in this document are superseded. They came from a benchmark that leaked the answer, from rules tuned on the test words, or from a simulation built on them. Do not quote them. Current values: [docs/CORRECTIONS_2026-12-26.md](../CORRECTIONS_2026-12-26.md).

## Completed in `v0.1.0` (Dec 11, 2026)
- Baseline FastAPI + Gradio service, EasyOCR, BanglaBERT NER, baseline Noisy-OR risk scorer, initial XGBoost matcher, Docker CPU image.

## Shipped in `v0.2.0` (Dec 14, 2026)
- `MoNCE-Tri v3` monotonic risk scorer (`0/100k` violations, F1 `0.9820`, AUROC `0.9839`).
- `AttestationGuard` HMAC-SHA256 Sybil fake-benign-link defense.
- `MondrianConformalTriage` ($\alpha=3\%$, Bangla FPR `1.06%`, Latin FPR `1.43%`, parity `-0.26 pp`).
- `CW-ALG v3` clinical OCR lexicon gate + 3-way selective triage (`AURC=0.14543`).
- `Matcher-XGBoost` SNR gate (`payment_redirect >= 0.994`, `471.72x` CPU speedup).
- OpenAPI 3.1 + JSON Schemas + Postman collection (`integration/`).
- Solidity `AasthaMilestoneEscrow.sol` + Hardhat + Polygon Amoy deployment (`blockchain/`).
- Spring Boot 3 Gateway, Next.js 15 Verification Portal, Flutter SDK, PostgreSQL Flyway migrations, Docker Compose, GitHub Actions CI/CD, Prometheus/Grafana, Offline Live HTML Dashboard, and 10-slide Progress Update Deck.

## Scheduled for `v0.3.0`
- Live Polygon Amoy <-> Spring Boot Web3j relay integration test.
- H200/Kaggle GPU checkpoint integration from `gpu_vm_pack_v2`.
- End-to-end staging deployment on UIU lab server.
