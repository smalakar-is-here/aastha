# Aastha: Project Brief (from the Group 7 SE Lab deck)

Source: [presentation/Group_7_AASTHA Presentation.pptx](presentation/Group_7_AASTHA%20Presentation.pptx) (22 slides). Raw slide text: [presentation/slides-text.md](presentation/slides-text.txt).

**Full title:** Aastha: AI-Assisted Fundraising Verification and Blockchain-Based Accountability Platform
**Tagline:** Verify Before You Donate. Track After You Donate.
**Course:** Software Engineering Lab, Section I, Dept. of CSE, UIU. Instructor: Md Muhaiminul Islam Nafi.
**Team:** Team Anirban (অনির্বাণ): Mahmudul Hasan, Swagotam Malakar (0112231068, ML lead, owner of this workspace), Sharif Ahmed, Nishat Rasul, Sayket Kumar Dip.

## 1. Problem (slides 3–8)

Donors in Bangladesh can't easily tell which appeals to trust. There are two gaps:

| Gap | Symptoms |
|---|---|
| **Pre-donation verification** | Unverified claims; documents that don't match the claim or are reused; the same appeal posted on several platforms; Facebook posts can't be checked |
| **Post-donation accountability** | Only totals and self-reported updates; one party controls the financial logs; no independent disbursement audit |

Evidence is spread across personal bKash/Nagad accounts, crowdfunding sites, messaging apps, hospital papers and social posts.

**Existing BD platforms** (EkSho, Favorneed, PasheAchi) host campaigns and verify them by hand. None of them automates:
1. External appeal verification (scan a social post before donating)
2. Cross-source case linking (same beneficiary or case across posts and platforms)
3. Claim-evidence consistency (post claims vs uploaded documents)
4. Independent financial auditability (multi-party records instead of one admin's database)

**Primary research domain: medical fundraising,** because it comes with structured clinical documents. The two secondary categories are disaster/humanitarian relief and personal/social emergency.

## 2. System workflow (slide 10)

1. Campaign submission or external post
2. Category-aware evidence collection
3. **AI and multimodal analysis** ← ML
4. **Human-in-the-loop review** ← ML supplies the signals
5. Approved campaign
6. BDT donation
7. Fund allocation
8. Disbursement and receipt hash
9. Multi-party audit

## 3. ML/AI scope (slides 11–13): my portion

### 3.1 Medical Evidence Intelligence (slide 11): the primary research module
- **Inputs:** Bangla/Banglish campaign text, hospital cost estimates, diagnostic reports, invoices, prescriptions.
- **BanglaBERT:** entity and claim extraction (patient, hospital, amount, diagnosis).
- **OCR/HTR plus vision-language models:** document parsing, including handwritten prescriptions.
- **Perceptual hashing plus visual embeddings:** detect reused images and documents.
- **Example output:** the post says *Hospital A, BDT 4,00,000* but the document says *Hospital B, BDT 2,50,000*. The mismatch is flagged for a human verifier.

### 3.2 Cross-Source Case Linking (slide 12)
- An **evidence relationship graph** whose nodes are uploaded documents, NGO campaigns, Facebook appeals, hospitals, a **pseudonymous beneficiary ID**, and **keyed-HMAC payment identifiers**.
- It must tell **legitimate support** (one patient across several campaigns, consistent documents, payments going to the same beneficiary) apart from **unauthorized reuse** (one document under several identities, inconsistent patient or hospital details, payments going to different beneficiaries).

### 3.3 Hybrid Risk Assessment and Explainability (slide 13)
- Combines **rule-based field checks**, **XGBoost/CatBoost entity matching**, **multimodal consistency signals** and **graph anomalies**.
- Output levels: **Low Concern / Review Required / High Concern**.
- **SHAP-based warning reasons** explain each signal.
- AI assists and humans decide. A duplicate match is a review signal and never an automatic rejection.

### 3.4 Stack and constraints (slides 17–18)
- **AI microservice:** Python, FastAPI, PyTorch, BanglaBERT, OCR/HTR, OpenCV, XGBoost/CatBoost.
- **Storage:** PostgreSQL with pgvector and graph relationships, plus encrypted object storage.
- **Risks and planned mitigations:**
  - No public dataset: build a de-identified benchmark and simulate mismatches in a controlled way.
  - Noisy handwritten prescriptions: hybrid OCR/HTR, confidence thresholds, human review.
  - False positives: treat matches as review signals only.

## 4. Other modules (teammates)

| Module | Tech |
|---|---|
| Core backend | Spring Boot (REST, WebSocket) |
| Frontend | Next.js / React. Donor portal (TrustScan Facebook post scanner, live fund tracker), fundraiser dashboard, verifier/admin console (AI mismatch alerts, duplicate case graph viewer), auditor explorer |
| Blockchain | Hyperledger Fabric chaincode. On-chain: case registration, evidence hash, approval signature, BDT payment reference, allocation, disbursement, expense receipt hash. No cryptocurrency, and patient data stays off-chain and encrypted |
| Payments | bKash/Nagad sandbox gateway |

**ML ↔ other modules touchpoints:** Spring Boot calls the FastAPI service. Evidence hashes go to Fabric. The admin console shows risk levels, SHAP reasons and the case graph. Contracts live in [../integration/](../integration/).

## 5. Timeline (slide 19, 14 weeks)

| Weeks | Phase |
|---|---|
| W1–3 | Literature review and dataset design |
| W4–6 | AI and document pipeline |
| W7–10 | Case linking and blockchain |
| W10–12 | Integration and testing |
| W13–14 | Evaluation and thesis/report |

Team roles on the slide: Backend & Architecture · NLP & Document AI · ML & Case Graph · Blockchain & Audit · Frontend & UI/UX.

## 6. Problems in the deck (fix before resubmitting)
- Slide 2: ~~duplicate ID~~ fixed in both the workspace copy and the OneDrive original (Swagotam Malakar, 0112231068). Nishat Rasul keeps 0112230981.
- Slide 7: "auditenity" should probably be "auditability".
- Slide 17: "Hyperleder" should be "Hyperledger".
- Slide 11: "OCR/HR" should be "OCR/HTR" (slide 17 uses HTR).
