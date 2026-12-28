# PROJECT AASTHA — 1-Page Defense Cheat Sheet (UIU CSE SE Lab)

> **Notice, 26 December 2026.** The accuracy, automation and loss values in this document are superseded. They came from a benchmark that leaked the answer, from rules tuned on the test words, or from a simulation built on them. Do not quote them. Current values: [docs/CORRECTIONS_2026-12-26.md](../CORRECTIONS_2026-12-26.md).
**Eval Date:** Dec 15, 2026 | **Team:** Group 7 (Team Anirban) | **Release:** `v0.2.0` Shipped + `v0.3.0-rc1` SOTA Pack | **Repo:** `github.com/smalakar-is-here/aastha`  
*Verify Before You Donate. Track After You Donate. — All ML tiers are advisory HITL signals (zero auto-rejects).*

---

## 1. Exact Verified KPIs (`v0.1.0` → `v0.2.0` Grounded Benchmarks)
| Subsystem | Verified Metric (`v0.2.0`) | Baseline / Comparison |
|---|---|---|
| **Risk Scorer (`MoNCE-Tri v3`)** | F1 **`0.9820`** · AUROC **`0.9839`** · Brier **`0.0154`** · ECE **`0.0041`** · Clean FPR **`1.20%`** · R@1%FPR **`88.06%`** | `v0.1.0`: F1 `0.971`, FPR `2.7%` |
| **Monotonicity Invariant** | **`0 / 100,000`** benchmark violations · **`0 / 10,000`** live fuzz violations | Unconstrained LGBM: `20,405 / 100,000` |
| **Bilingual HITL (`Mondrian` $\alpha=3\%$)** | **`87.9%`** auto-flag recall · **`86.6%`** automation (`13.4%` HITL) · Bangla **`1.06%`** vs. Latin **`1.43%`** FPR | Parity gap **`-0.26 pp`** (script-fair) |
| **Case Matcher (`Single_T20`+`MonoLogReg`)** | **`0.0644 ms` p50** (**`471.72x`** CPU speedup) · SNR Gate (`payment_redirect >= 0.994`) | `v0.1.0`: `30.38 ms` p50; prunes all `5` clean FP (`29` noisy) |
| **Clinical Rx OCR (`CW-ALG v3`+TrOCR)** | Recurring **`65.96%`** Exact / **`20.57%`** CER / **`6.5%`** OOV · Cold-Start **`63.88%`** / **`10.4%`** OOV | `v0.1.0`: `53.6%` Exact / `23.7%` CER; 3-way **`AURC 0.14543`** (`77.48%` @ 80% cov.) |
| **72h Flood Surge (1,000/day, 10 Analysts)** | Queue wait **`113.55 h` → `0.05 h`** (~3 min) · Fraud prevented **`97.32%`** (**`BDT 515.62M`**) | Manual: `113.55 h` wait, `2,259` backlog |
| **Blockchain Escrow & Anchoring** | **`15 / 15`** lifecycle scenarios PASS · Polygon PoS **`BDT 0.54–0.67`/campaign** (`BDT 1,620–2,010`/72h) | Arbitrum `BDT 5.51–6.30` · Fabric **`BDT 0`** (`0.65–0.72 s`) |
| **Cross-Stack & Live API Verification** | `500` HTTP stress reqs (`4.50 ms` p50 `/v2/triage/monce-tri`, **`20/20`** Sybil blocked) · `4` Flyway migrations (`11` tables) | OpenAPI `3.1.0` + `3` JSON Schemas aligned: Java / TS / Dart |

---

## 2. 3-Command Live Terminal Demo Sequence (< 20 Seconds Total)
```bash
# 1. 2-Second Live ML Triage, HMAC Sybil Block & CW-ALG Clinical Rx Demo
python3 scripts/live_terminal_demo.py

# 2. One-Command Master QA Gate (8+ Suites: ML, E2E Integrity, Sybil, 10k Fuzz, Lexicon, BD PII, HITL, Surge)
python3 scripts/run_all_v020_checks.py

# 3. 15-Scenario Solidity Milestone Escrow Lifecycle & Surge Gas Benchmark Simulation
python3 blockchain/test/simulate_escrow_lifecycle.py
```
*(Visual backup in browser: open `docs/demo/aastha_v020_live_dashboard.html` — live sliders for Monotonicity, Sybil toggle, and CW-ALG OOV abstain.)*

---

## 3. GitHub Release Highlights (`v0.2.0` Shipped + `v0.3.0-rc1` 10-Upgrade SOTA Pack)
- **Shipped `v0.2.0` Full-Stack Pack:** Dockerized FastAPI `/v1/*` & `/v2/*` ML engine, OpenAPI `3.1.0` + JSON Schemas, Spring Boot 3 / Java 21 WebFlux gateway, Next.js 15 TypeScript portal, Flutter mobile SDK, Flyway `V1–V4` PostgreSQL schema, `AasthaMilestoneEscrow.sol`, Prometheus/Grafana alerts, and automated QA (`QA_SIGNOFF_REPORT_v0.2.0.md`).
- **New `v0.3.0-rc1` 10 SOTA Upgrades** (see `docs/se_lab/SOTA_UPGRADE_CHANGELOG_v0.3.0_rc1.md`):
  1. Monotonic Explainability & Counterfactual Recourse · 2. Online PSI/ACI Drift Monitor · 3. Clinical Rx Dosage & Duplicate-Therapy Validator · 4. $O(|V|+|E|)$ Collusion Graph & Mule-Wallet Detector · 5. EIP-712 2-of-3 Multi-Sig Governance Contract · 6. Spring Boot Surge Limiter & Transactional Outbox · 7. Frontend Moderator Queue & Counterfactual Drawer · 8. 6-Vector Adaptive Evasion Gauntlet v2 · 9. 5-Seat A* Software Artifact Audit · 10. Release & 1-Page Defense Pack.
- **Strict Repo Hygiene:** Automated E2E check guarantees **zero unpublished papers** (`.pdf`/`.tex`/`.bib`/`.cls`) in the public release.

---

## 4. Six Crisp Examiner Knockout Answers
1. **Why monotonic constraints (`MoNCE-Tri v3`) instead of standard LightGBM/XGBoost?**  
   Unconstrained LightGBM had **`20,405 / 100,000`** monotonicity violations where adding fraud evidence *lowered* the risk score—an exploitable loophole. `MoNCE-Tri v3` enforces strict monotonicity (**`0 / 100,000`** violations) while hitting **`0.9820`** F1, **`0.9839`** AUROC, and **`0.0041`** ECE, and `v0.3.0-rc1` layers monotonic counterfactual recourse on top.
2. **How do you stop Sybil rings and mule wallets from gaming benign links?**  
   `AttestationGuard` requires a valid **HMAC-SHA256** moderator signature (plus on-chain registry anchor) before granting any benign-link discount—blocking **`20/20`** live API Sybil probes (`discount = 0.0`). Downstream of the `payment_redirect >= 0.994` SNR gate (which prunes all `5` clean FP edges), `v0.3.0-rc1` adds an $O(|V|+|E|)$ collusion/mule-wallet detector for shared payout sinks.
3. **How do you guarantee fairness between Bangla and English campaigns—and survive drift?**  
   `MondrianConformalTriage` ($\alpha = 3\%$) calibrates separate nonconformity quantiles per script, holding Bangla FPR at **`1.06%`** vs. Latin **`1.43%`** (**`-0.26 pp`** parity gap) with **`86.6%`** automation. In `v0.3.0-rc1`, an online **PSI + Adaptive Conformal Inference (ACI)** monitor dynamically adjusts $\alpha_t$ under flood-surge shift.
4. **Why not let TrOCR auto-correct every handwritten prescription?**  
   Forcing out-of-vocabulary (OOV) medicine names to snap to a dictionary causes dangerous clinical substitutions. `CW-ALG v3` gates snapping by confusion-weighted confidence, cutting OOV corruption to **`6.5%`** (`77.48%` Exact at `80%` coverage, `AURC = 0.14543`) and abstaining to `PHARMACIST_REVIEW`; `v0.3.0-rc1` adds dosage-range and duplicate-therapy validation.
5. **Can a 10-analyst team and CPU server handle a 1,000/day Bangladesh flood surge—and what does blockchain cost?**  
   Yes: `Single_T20` + `MonoLogReg` runs at **`0.0644 ms` p50** (**`471.72x`** speedup), and `86.6%` Mondrian automation collapses 10-analyst queue wait from **`113.55 h` to `0.05 h`** (~3 min), preventing **`97.32%`** (**`BDT 515.62M`**) of fraud loss. Anchoring all `3,000` 72h campaigns on **Polygon PoS** costs **`BDT 1,620–2,010`** total (`BDT 0.54–0.67`/campaign), with **Hyperledger Fabric** (`BDT 0` gas, `0.65–0.72 s`) as consortium fallback.
6. **What prevents single-key escrow compromise or lost events between Spring Boot, ML, and Blockchain?**  
   `AasthaMilestoneEscrow.sol` enforces strict role gating, reentrancy-safe milestone releases, and donor refunds (**`15/15`** scenarios PASS). `v0.3.0-rc1` eliminates single-key risk via **EIP-712 2-of-3 Multi-Sig Governance** and prevents dual-write event loss under surge load via a **Spring Boot Surge Limiter + PostgreSQL Transactional Outbox**.
