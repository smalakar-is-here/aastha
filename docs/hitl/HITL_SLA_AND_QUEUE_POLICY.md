# HITL SLA & Surge Queue Policy (`v0.2.0`)

> **Notice, 26 December 2026.** The accuracy, automation and loss values in this document are superseded. They came from a benchmark that leaked the answer, from rules tuned on the test words, or from a simulation built on them. Do not quote them. Current values: [docs/CORRECTIONS_2026-12-26.md](../CORRECTIONS_2026-12-26.md).

## Verified 72-Hour Flood Surge Benchmark (1,000 Campaigns/Day)
- **Default Operating Point:** Mondrian Conformal $\alpha = 0.03$ (`3%` target error budget per script stratum).
- **Automation Rate:** `86.6%` (`AUTO_APPROVE` + `AUTO_FLAG` handled without human queue blocking).
- **Auto-Flag Recall:** `87.9%` (`97.32%` fraud loss prevented = `BDT 515.62M`).
- **10-Analyst Queue Wait Time:** Reduced from `113.55 hours` (manual review baseline) to `0.05 hours` (~3 minutes).

## Escalation SLAs
- `AUTO_FLAG` appeals: `< 4 hours`
- `HUMAN_REVIEW` campaign verification: `< 15 minutes` (under normal & surge load)
- `PHARMACIST_REVIEW` OOV prescription check: `< 30 minutes`
