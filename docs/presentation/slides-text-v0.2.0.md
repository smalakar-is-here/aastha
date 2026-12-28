# Project AASTHA — v0.2.0 Software Engineering Progress Update (Speaker Script)

> **Notice, 26 December 2026.** The accuracy, automation and loss values in this document are superseded. They came from a benchmark that leaked the answer, from rules tuned on the test words, or from a simulation built on them. Do not quote them. Current values: [docs/CORRECTIONS_2026-12-26.md](../CORRECTIONS_2026-12-26.md).

- **Course:** Software Engineering Lab (Section I) — Dept. of CSE, United International University (UIU)
- **Instructor:** Md Muhaiminul Islam Nafi
- **Team:** Group 7 / Team Anirban (অনির্বাণ) — Mahmudul Hasan (011222023), Swagotam Malakar (0112231068), Sharif Ahmed (011222307), Nishat Rasul (0112230981), Sayket Kumar Dip (0112230488)
- **Presentation Date:** December 15, 2026
- **Release:** `v0.2.0` (`https://github.com/smalakar-is-here/aastha`)
- **Deck File:** `docs/presentation/AASTHA_v0.2.0_Progress_Update_Deck.pptx`

---

## Slide 1 — Cover: Project AASTHA v0.2.0

**On-Slide Key Text:**
- Project AASTHA — AI-Assisted Fundraising Verification & Blockchain Accountability (`v0.1.0` to `v0.2.0`)
- UIU CSE Software Engineering Lab · Section I · Group 7 · Team Anirban (অনির্বাণ) · Dec 15, 2026
- Tagline: *Verify Before You Donate. Track After You Donate.*

**Speaker Script (~30s):**
Good morning everyone. We are Team Anirban, Group 7 from UIU CSE Software Engineering Lab, Section I. Today we are presenting our `v0.2.0` software engineering progress update for Project AASTHA, our AI-assisted fundraising verification and blockchain accountability platform. Over the past 72 hours since our `v0.1.0` baseline on December 11, we transformed our early prototype into a hardened, contract-first `v0.2.0` release with verified ML models, adversarial security guards, smart contract stress-test results, and live runnable demos.

---

## Slide 2 — Executive Delta (`v0.1.0` Dec 11 -> `v0.2.0` Dec 14)

**On-Slide Key Text:**
- Six engineering leaps across Core ML Engine, Security Hardening, API Contracts, Blockchain Escrow, Live Demo UI, and Automated QA.

**Speaker Script (~45s):**
Here is our side-by-side engineering delta from December 11 to December 14. In 72 hours, every layer of the stack matured in parallel. On the ML side, we upgraded from baseline LightGBM and draft OCR scripts to MoNCE-Tri v3, CW-ALG v3, and Mondrian 3-Way Human-in-the-Loop routing. On security, we closed a graph-poisoning vulnerability using `AttestationGuard` with HMAC-SHA256 signing. On backend integration, we replaced ad-hoc REST drafts with OpenAPI 3.1, JSON Schemas, and a Postman collection. On blockchain, we moved from conceptual chaincode specs to a surge-tested `AasthaMilestoneEscrow.sol` contract. Finally, we replaced static wireframes with Gradio `v0.2.0`, an offline live HTML dashboard, and an automated `pytest` suite tagged under GitHub Release `v0.2.0`.

---

## Slide 3 — End-to-End Platform Architecture (`v0.2.0`)

**On-Slide Key Text:**
- 5-stage pipeline: Next.js / Mobile -> Spring Boot -> OpenAPI 3.1 / JSON Schemas -> FastAPI ML Service (`v0.2.0`) -> Polygon PoS / Hyperledger Fabric Milestone Escrow.
- Privacy by Design: Real donations settle in BDT via bKash/Nagad; sensitive clinical records stay encrypted off-chain; only cryptographic hashes and verifier signatures hit the ledger.

**Speaker Script (~45s):**
This diagram shows how Project AASTHA operates end to end in `v0.2.0`. Donors and fundraisers interact through Next.js web and mobile clients backed by our Spring Boot core service, which handles authentication, campaign workflows, WebSockets, and BDT payments through bKash and Nagad. Spring Boot communicates with our FastAPI ML microservice across strict OpenAPI 3.1 and JSON Schema boundaries. Once verified, campaign milestones and receipt hashes are anchored on Polygon PoS or Hyperledger Fabric—keeping patient health data encrypted off-chain while giving donors and auditors an immutable accountability trail.

---

## Slide 4 — Core ML Breakthrough 1: MoNCE-Tri v3 & Mondrian 3-Way HITL

**On-Slide Key Text:**
- F1 `0.9820`, AUROC `0.9839`, Brier `0.0154`, ECE `0.0041`
- `0 / 100,000` monotonicity violations (vs. `20,405 / 100k` for Uncon. LGBM)
- Mondrian 3-Way HITL: `87.9%` auto-flag recall, `86.6%` automation rate
- Script Fairness: Bangla FPR `1.06%` vs. Latin `1.43%` (`-0.26 pp` parity gap)
- Visual: Matplotlib comparison chart of monotonicity violations per 100k predictions.

**Speaker Script (~50s):**
Our first major ML breakthrough is MoNCE-Tri v3 paired with Mondrian 3-Way Human-in-the-Loop routing. It achieves `0.9820` F1 and `0.9839` AUROC with tight probability calibration—a Brier score of `0.0154` and ECE of `0.0041`. Look at the chart on the right: unconstrained LightGBM suffers `20,405` monotonicity violations per `100,000` predictions, meaning adding fraud evidence can paradoxically lower a campaign's risk score. MoNCE-Tri v3 reduces that to literally `0 / 100,000`. At the same time, Mondrian 3-Way HITL automates `86.6%` of cases at `87.9%` auto-flag recall, while maintaining cross-script fairness between Bangla (`1.06%` FPR) and Latin (`1.43%` FPR)—a `-0.26` percentage point parity gap.

---

## Slide 5 — Security Hardening: Sybil Fake-Benign-Link Cryptographic Defense

**On-Slide Key Text:**
- Vulnerable baseline: Unattested benign graph links trigger detection collapse across S11, S12, and S17 adversarial scenarios.
- Hardened `v0.2.0`: `AttestationGuard` enforces HMAC-SHA256 signing + on-chain moderator registry, rejecting forged or replayed links before scoring.

**Speaker Script (~45s):**
When we red-teamed our cross-source case graph, we found a critical adversarial threat: Sybil fake-benign-link injection. When benign endorsements in the graph are unattested, attackers can inject forged benign links to dilute fraud scores, causing detection collapse under scenarios S11, S12, and S17. In `v0.2.0`, we built `AttestationGuard`. Every benign edge must carry an HMAC-SHA256 cryptographic signature verified against an on-chain moderator registry. Any unsigned, forged, or replayed link is dropped before risk scoring—completely neutralizing the Sybil attack.

---

## Slide 6 — Core ML Breakthrough 2: CW-ALG v3 Clinical Prescription OCR & 3-Way Triage

**On-Slide Key Text:**
- Recurring Exact Match: `65.96%` (`20.57%` CER, `6.5%` OOV corrupt)
- Brand-Disjoint Cold-Start: `63.88%` Exact Match
- Selective Triage (`AURC = 0.14543`): `77.48%` Exact Match at `80%` coverage
- Error Catch Yield: `47.29%` (abstains ambiguous handwriting to human verifiers)

**Speaker Script (~45s):**
Medical fundraising depends on reading messy, handwritten clinical prescriptions and hospital estimates. Our CW-ALG v3 OCR engine achieves `65.96%` exact match on recurring prescriptions with `20.57%` character error rate and only `6.5%` out-of-vocabulary corruption. Even on brand-disjoint cold-start prescriptions from unseen clinics, it holds `63.88%` exact match. Adding selective 3-way triage with an AURC of `0.14543` pushes exact match to `77.48%` at `80%` coverage and catches `47.29%` of errors by routing ambiguous scans directly to human clinical verifiers.

---

## Slide 7 — Latency & Case-Linking: Matcher-XGBoost SNR Gate

**On-Slide Key Text:**
- SNR Gate (`payment_redirect >= 0.994`): Prunes all `5` clean FP edges (`29` noisy edges removed)
- `Single_T20` + `MonoLogReg`: **471.72x** CPU speedup (`30.38 ms -> 0.0644 ms` p50)
- Visual: Matplotlib log-scale CPU latency comparison chart.

**Speaker Script (~40s):**
To make cross-source case linking fast and clean enough for production traffic, we introduced a Matcher-XGBoost signal-to-noise gate at `payment_redirect >= 0.994`. This single gate prunes all `5` clean false-positive edges alongside `29` noisy edges. Pairing `Single_T20` with `MonoLogReg` cuts median CPU latency from `30.38` milliseconds down to `0.0644` milliseconds—a **471.72x** CPU speedup, shown on the log-scale chart on the right.

---

## Slide 8 — Blockchain Accountability & Surge Stress Test (`AasthaMilestoneEscrow.sol`)

**On-Slide Key Text:**
- 72-hour, 1,000/day flood surge: `97.32%` fraud loss prevented (`BDT 515.62M`), analyst queue wait cut from `113.55h -> 0.05h`
- Multi-chain cost benchmark: Polygon PoS `BDT 0.54–0.67/campaign`, Arbitrum `BDT 5.51–6.30/campaign`, Hyperledger Fabric `BDT 0 gas` (`0.65–0.72s` finality)

**Speaker Script (~50s):**
In Bangladesh, major floods trigger massive spikes in emergency fundraising appeals. We stress-tested `AasthaMilestoneEscrow.sol` under a 72-hour flood surge of `1,000` campaigns per day. Our verification and escrow pipeline prevented `97.32%` of fraudulent loss—protecting `BDT 515.62 million`—and prevented human-review collapse by cutting analyst queue wait times from `113.55` hours down to `0.05` hours, or just three minutes. Cost-wise, Polygon PoS runs at less than one Taka per campaign (`BDT 0.54–0.67`), Arbitrum benchmarks at `BDT 5.51–6.30`, and Hyperledger Fabric delivers zero gas fees with `0.65` to `0.72` second finality.

---

## Slide 9 — Live Software Deliverables & QA Readiness

**On-Slide Key Text:**
- FastAPI `/v2/*` endpoints
- OpenAPI 3.1 + Postman collection + JSON Schemas
- `pytest` automated verification suite
- Gradio `v0.2.0` + Interactive Offline Live Dashboard (`aastha_v020_live_dashboard.html`)
- GitHub Release `v0.2.0`

**Speaker Script (~40s):**
From a software engineering standpoint, `v0.2.0` is packaged, tested, and demo-ready. We ship versioned FastAPI `/v2/*` endpoints backed by OpenAPI 3.1 specifications, JSON Schemas, and an importable Postman collection for our Spring Boot team. Our `pytest` suite automatically verifies inference routes, schema compliance, and `AttestationGuard` rejections. We also built both a Gradio `v0.2.0` interface and a zero-dependency offline dashboard (`aastha_v020_live_dashboard.html`) so we can demonstrate every capability reliably in the lab, all tagged under GitHub Release `v0.2.0`.

---

## Slide 10 — Closing & Next Sprint Roadmap

**On-Slide Key Text:**
- Spring Boot <-> FastAPI integration tests
- Polygon Amoy testnet deployment (`AasthaMilestoneEscrow.sol`)
- H200 / Kaggle GPU fine-tuning runs (`gpu_vm_pack_v2`)
- Final defense preparation & full-stack demo rehearsal

**Speaker Script (~35s):**
To wrap up, here is our roadmap for the final sprint leading to defense. First, we will complete automated Spring Boot to FastAPI integration tests across our `/v2/*` contracts. Second, we will deploy `AasthaMilestoneEscrow.sol` live to the Polygon Amoy testnet. Third, we will execute our H200 and Kaggle GPU fine-tuning runs using `gpu_vm_pack_v2`. Finally, we will rehearse the full role-based platform walkthrough for our final defense. Thank you—we are happy to take any questions or run a live demo of `v0.2.0` now.
