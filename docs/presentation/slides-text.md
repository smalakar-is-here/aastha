
=== Slide 1 ===
SOFTWARE ENGINEERING LAB  |  SECTION: I
✚
Medical Fundraising
Primary Focus
⛑
Disaster & Humanitarian Relief
◎
Personal & Social Emergency
PRESENTED BY
Team Anirban (অনির্বাণ)
COURSE INSTRUCTOR
Md Muhaiminul Islam Nafi
INSTITUTION
Dept. of CSE, United International University (UIU)
Aastha
AI-Assisted Fundraising Verification
and Blockchain-Based Accountability Platform
Verify Before You Donate. Track After You Donate.

=== Slide 2 ===
Mahmudul Hasan – 011222023
Swagotam Malakar - 0112231068
Sharif Ahmed - 011222307
Nishat Rasul - 0112230981
Sayket Kumar Dip - 0112230488
Meet Our Team

=== Slide 3 ===
A Donor’s
Dilemma
Is the medical emergency genuine?
Does the document match the claim?
Has this same case been used elsewhere?
Where will the money actually go?
People are willing to help, but they lack a reliable way to know whom to trust.
Please help my brother
for urgent kidney treatment.
We need BDT 4,00,000
via bKash.
Hospital Report

=== Slide 4 ===
Medical Support
A patient needs urgent surgery and hospital care.
Disaster Relief
A flood-affected family needs emergency relief supplies.
Personal Emergency
An individual needs urgent financial support after an accident.
Different needs. One common challenge: Trust and Accountability.
One Problem, Three Fundraising Contexts

=== Slide 5 ===
Problem Definition
Pre-Donation
Verification Gap
Claims may be unverified, and documents may be mismatched or reused.
Duplicate appeals can appear across platforms.
External social media posts are difficult to verify.
Post-Donation
Accountability Gap
Platforms may show only aggregate totals and self-reported updates.
Financial logs may be controlled by a single party.
Independent disbursement auditing may be unavailable.

=== Slide 6 ===
Stakeholder and Information Fragmentation
Donors
Beneficiaries
Individual Fundraisers
NGOs
Independent Verifiers
Evidence and financial records are fragmented across platforms and personal accounts.
Personal bKash or Nagad accounts
Crowdfunding sites
Messaging apps
Hospital papers
Hospitals
HOSPITAL
Social posts

=== Slide 7 ===
Existing Platforms in Bangladesh
EkSho
Multicategory campaigns
live raised/goal tracking
NID verification
3-layer manual internal audit
MFS/bank payouts.
Favorneed
Identity and document review
independent doctor approval for medical cases
wallet tracking
fraud reporting
AI detection noted as a future plan
PasheAchi
Community campaigns
ID verification
Withdrawal dashboard
100% manual MFS transaction verification by compliance teams.
Key Observation
Public documentation confirms strong campaign hosting and manual verification, while leaving research opportunities in automated cross-source case linking, multimodal claim-evidence consistency, and multi-party blockchain auditenity.

=== Slide 8 ===
The Remaining Research Gap
External Appeal Verification
Assess fundraising posts encountered on social media before donating.
Cross-Source Case Linking
Identify when the same beneficiary or case appears across posts or platforms.
Claim-Evidence Consistency
Automatically check for mismatches between post claims and uploaded documents.
Independent Financial Auditability
Move from single-admin database
logs to multi-party verifiable records.
Medical fundraising
is the primary research domain because it provides structured clinical documents.

=== Slide 9 ===
Introducing Aastha
One unified, multicategory fundraising
verification and accountability platform.
Before Donation
External post scanning, multimodal evidence extraction, cross-source duplicate linking, and human-verified approval.
Aastha
After Donation
BDT payment-linked tracking, authorized allocation, disbursement proof, and consortium blockchain auditing.

=== Slide 10 ===
Unified System Workflow
1
Campaign Submission / External Post
2
Category-Aware Evidence Collection
3
AI & Multimodal Analysis
4
Human-in-the-Loop Review
5
6
BDT Donation
7
Fund Allocation
8
Disbursement & Receipt Hash
9
Approved Campaign
Multi-Party Audit

=== Slide 11 ===
AI/DL Module: Medical Evidence Intelligence
Primary Research Module
Inputs:
Bangla/Banglish campaign text, hospital cost estimates, diagnostic reports, invoices, and prescriptions.
সুস্থ সমাজ
সবার জন্য
HOSPITAL
COST ESTIMATE
DIAGNOSTIC
REPORT
Pipeline:
BanglaBERT for entity and claim extraction.
OCR/HR and Vision-Language Models for document parsing.
Perceptual Hashing and visual embeddings for image reuse detection.
BanglaBERT
for entity and
claim extraction.
OCR/HR and Vision-Language Models for document parsing.
Perceptual Hashing and visual embeddings for image reuse detection.
Hospital A
Post claim:
Hospital A,
BDT 4,00,000
Hospital B
Document:
Hospital B,
BDT 2,50,000
Mismatch flagged for human verifier review.
PRESCRIPTION
INVOICE

=== Slide 12 ===
ML Module: Cross-Source Case Linking
Evidence Relationship Graph
Uploaded
Documents
NGO
Campaigns
Pseudonymous
Beneficiary ID
Keyed-HMAC
Payment Identifiers
Legitimate Support
Same patient linked across multiple campaigns
Consistent documents and hospital records
Multiple payments to the same beneficiary
Unauthorized Document Reuse
Same document linked to different identities
Inconsistent patient and hospital information
Payments routed to different beneficiaries
Facebook
Appeals
Hospitals

=== Slide 13 ===
Rule-Based
Field Checks
Multimodal
Consistency Signals
Graph
Anomalies
Human Review
Hybrid Risk Assessment & Explainability
Combine rule-based field checks, XGBoost/CatBoost entity matching, multimodal consistency signals, and graph anomalies.
Use SHAP-based warning reasons to explain risk signals.
AI provides assistance; authorized human reviewers make final decisions.
Low Concern
XGBoost/CatBoost
Entity Matching
Explainable Risk Signals
Review Required
High Concern

=== Slide 14 ===
Blockchain Accountability Layer
Hospital/NGO Verifier
Hyperledger Fabric Ledger
Independent
Auditor
1
Case Registration
2
Evidence
Hash
3
Approval
Signature
4
BDT Payment
Reference
5
Allocation
6
Disbursement
7
Expense
Receipt Hash
Real donations are made in BDT via bKash/Nagad gateway;
no cryptocurrency.
Sensitive patient data remains in encrypted off-chain storage.
Platform
Operator
BDT

=== Slide 15 ===
Three Categories, One Platform
Medical Fundraising – Primary Research Focus
Hospital estimates, diagnostic reports, and doctor or hospital verification.
Disaster & Humanitarian Relief
Affected-area data, NGO or local verification, and relief distribution invoices.
Personal & Social Emergency
Identity verification, incident proof, and supporting institutional documents.
One Common Trust & Audit Engine

=== Slide 16 ===
User Experience and Role-Based Dashboards
Donor Portal
Aastha TrustScan external Facebook post scanner, verified campaign discovery, and live fund tracker.
Fundraiser Dashboard
Category selection, document upload, milestone withdrawal requests, and receipt submission.
Verifier / Admin Console
AI mismatch alerts, duplicate case graph viewer, and human approval workflow.
Auditor Explorer
Multi-party signature verification and immutable transaction trail.

=== Slide 17 ===
AI Microservice:
Python, FastAPI, PyTorch, BanglaBERT, OCR/HTR, OpenCV, XGBoost/CatBoost
Data & Storage:
PostgreSQL (pgvector / graph relationships), Encrypted Object Storage
Blockchain:
Hyperleder Fabric (Chaincode) + bKash/Nagad Sandbox Gateway
System Architecture and Technology Stack
Spring Boot (REST APIs, WebSocket)
Core Backend:
Next.js / React
Frontend:

=== Slide 18 ===
Strengths, Challenges and Risk Mitigation
Key Strengths
Bangla-aware multimodal verification.
Cross-source case graph.
Human-in-the-loop safety.
Privacy-preserving multi-party audit.
Challenges & Mitigations
Dataset scarcity: de-identified benchmark and controlled mismatch simulation.
Handwritten prescription noise: hybrid OCR/HTR, confidence thresholds, and human review.
False positives: treat duplicate matches as review signals, never auto-rejections.
Oracle problem: require authorized verifier signatures and hospital invoice confirmation.

=== Slide 19 ===
Team Responsibilities and 14-Week Timeline
Backend &
Architecture
NLP &
Document AI
ML & Case
Graph
Blockchain &
Audit
Frontend &
UI/UX
W10
Literature & Dataset 📽 design: W1–3
Integration & Testing:
W10-12
Evaluation &
Thesis/Report: W13–14
AI & Document Pipeline: W4–6
Case Linking & Blockchain: W7–10
W14
W13
W12
W11
W3
W4
W7
W8
W9
W2
W5
W6
W1

=== Slide 20 ===
Aastha
Verify Before You Donate. Track After You Donate.
Donate with confidence.
Track the disbursement.
Because every act of giving deserves trust.
Check for duplicates.
Verify the evidence.
Scan the post.

=== Slide 21 ===
Thank You

=== Slide 22 ===
Any Questions?

=== MEDIA ===
ppt/media/image372.gif 6941463
ppt/media/image373.gif 4381915
ppt/media/image374.gif 4076222
ppt/media/image2.png 1578143
ppt/media/image4.png 1573126
ppt/media/image144.png 1515653
ppt/media/image168.png 1472962
ppt/media/image193.png 1454275
ppt/media/image321.png 1452933
ppt/media/image292.png 1444141
ppt/media/image99.png 1440118
ppt/media/image31.png 1426116
ppt/media/image277.png 1425264
ppt/media/image118.png 1422175
ppt/media/image17.png 1417038
ppt/media/image79.png 1412392
ppt/media/image48.png 1400715
ppt/media/image241.png 1393812
ppt/media/image264.png 1388947
ppt/media/image356.png 1360782
ppt/media/image124.png 1331180
ppt/media/image322.png 1004289
ppt/media/image327.png 949433
ppt/media/image119.png 782805
ppt/media/image120.png 732076
