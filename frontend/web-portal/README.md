# Project AASTHA v0.2.0 — Web Verification Portal

> **Prototype of 0.2.0, do not build on it.** It calls `/api/v2/*`, which the team's backend does not have. The website is in [`frontend/src/`](../src/); see [the guide](../../integration/ML_INTEGRATION_GUIDE.md).

**UIU CSE Software Engineering Lab · Group 7 (Team Anirban)**  
Next.js 15 (App Router) + TypeScript + Tailwind CSS transparency & verification portal for Project AASTHA v0.2.0.

## Architecture

Browser clients talk exclusively to the **Spring Boot Backend** (`/api/v2/*`), which orchestrates:
- **MONCE-Tri** (`POST /api/v2/triage/monce-tri`) — Monotonic Cross-Modal Conformal Triage (`AUTO_APPROVE`, `HUMAN_REVIEW`, `AUTO_FLAG`)
- **CW-ALG** (`POST /api/v2/handwriting/cw-alg`) — Confidence-Weighted Adaptive Lexicon-Guided Bangla/English prescription OCR (DGDA Bangladesh lexicon)
- **SNR-Gate** — Sybil-resistant cross-case graph defense enforcing on-chain moderator benign-link attestations
- **Polygon PoS / Amoy Escrow** (`AasthaMilestoneEscrow.sol`) — Milestone-gated hospital disbursement (~`BDT 0.54–0.67` gas per release) with beneficiary/hospital wallet separation and automatic donor refund protection

## Directory Structure

```text
frontend/web-portal/
├── package.json
├── tsconfig.json
├── next.config.ts
├── README.md
└── src/
    ├── types/
    │   └── aastha-v020.ts                  # Strict v0.2.0 ML & Blockchain TS contracts
    ├── lib/
    │   └── aasthaApi.ts                    # Typed /api/v2/* client + offline mock toggle
    ├── components/
    │   ├── TriageBadge.tsx                 # Bilingual Bangla/Latin triage + Sybil badge
    │   ├── CampaignVerificationCard.tsx    # Monotonic risk, HMAC & CW-ALG Rx badges
    │   └── MilestoneEscrowTracker.tsx      # Interactive Polygon PoS milestone stepper
    └── app/
        ├── globals.css
        ├── layout.tsx
        └── campaigns/[id]/verify/
            └── page.tsx                    # Public campaign verification & escrow page
```

## Quick Start

```bash
npm install
npm run dev
```

Open one of the built-in verification scenarios:
- `http://localhost:3000/campaigns/CMP-2026-0812/verify` — `AUTO_APPROVE` (DMCH surgery, DGDA Rx verified, Milestone 1 released)
- `http://localhost:3000/campaigns/CMP-2026-0904/verify` — `HUMAN_REVIEW` (ambiguous conformal set, pharmacist review requested)
- `http://localhost:3000/campaigns/CMP-2026-SYBIL-99/verify` — `AUTO_FLAG` (SNR-Gate Sybil decoy blocked, donor refund unlocked)

## Environment Variables

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `NEXT_PUBLIC_AASTHA_API_BASE_URL` | `http://localhost:8080` | Spring Boot backend base URL |
| `NEXT_PUBLIC_AASTHA_MOCK_MODE` | `false` | Set to `true` to force offline demo fixtures (also auto-falls back if backend is offline) |
