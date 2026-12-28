# AI Governance, Script Parity & Fairness Audit (`v0.2.0`)

> **Notice, 26 December 2026.** The accuracy, automation and loss values in this document are superseded. They came from a benchmark that leaked the answer, from rules tuned on the test words, or from a simulation built on them. Do not quote them. Current values: [docs/CORRECTIONS_2026-12-26.md](../CORRECTIONS_2026-12-26.md).

## 1. Bilingual Script Parity (Bangla vs. Latin)
Under `MoNCE-Tri v3` with Mondrian conformal calibration ($\alpha = 0.03$), false positive rates are stratified across Bengali and Latin campaign submissions rather than pooled globally:
- **Bangla Script FPR:** `1.06%`
- **Latin Script FPR:** `1.43%`
- **Rank-Smoothed Parity Gap:** `-0.26 pp`
- **Clean FPR (Overall):** `1.20%`
- **Auto-Flag Recall ($\alpha = 3\%$):** `87.9%` (`86.6%` automation rate)

## 2. Structural Monotonicity Guarantee
- **Violations:** `0 / 100,000` positive-evidence perturbations (compared to `20,405 / 100,000` on unconstrained LightGBM).
- Adding verified fraud/reuse/payment-redirect evidence can never lower a campaign's risk score.

## 3. Human-in-the-Loop (HITL) Appeal & Safeguards
- Campaigns routed to `HUMAN_REVIEW` or `AUTO_FLAG` retain full evidence provenance for moderator inspection and donor protection.
- Benign-link discounts require cryptographic HMAC-SHA256 moderator attestation (`AttestationGuard`), preventing Sybil self-attestation abuse.
