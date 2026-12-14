# Project AASTHA — Blockchain Accountability & Milestone Escrow Module (`v0.2.0`)

Smart-contract accountability, MONCE-Tri AI attestation anchoring, Sybil-resistant benign-link registry, and milestone-gated hospital escrow for **Project AASTHA** (UIU CSE Software Engineering Lab — Group 7 / Team Anirban).

## Architecture Overview

`AasthaMilestoneEscrow.sol` (`Solidity ^0.8.24`) enforces four non-negotiable financial integrity controls on-chain:

1. **Beneficiary vs. Hospital Wallet Separation**: `createCampaign(...)` reverts if `beneficiaryWallet == hospitalWallet`. Escrowed milestone tranches are paid **directly** to `hospitalWallet` upon verified receipt submission, preventing fund diversion.
2. **On-Chain MONCE-Tri AI Triage Attestation**: The `AI_ORACLE_ROLE` (Spring Boot backend relaying `/v2/triage/monce-tri`) anchors `aiReportHash` (`bytes32`), `TriageDecision` (`AUTO_APPROVE`, `HUMAN_REVIEW`, `AUTO_FLAG`), and `riskScoreBps` (`0–10000`). An `AUTO_FLAG` decision immediately locks releases and transitions the campaign to `FLAGGED`.
3. **Moderator-Signed Benign-Link Registry (Sybil Defense)**: `registerAttestedBenignLink(...)` allows `MODERATOR_ROLE` wallets (directly or via EIP-191 off-chain moderator signatures) to attest genuine cross-campaign relationships. The ML service's `/v2/case-linking/snr-gate` endpoint only attenuates graph risk for links attested in this registry, blocking Sybil fake-benign-link dilution attacks.
4. **Milestone-Gated Releases & Donor Refunds**: `releaseMilestone(...)` requires either `AUTO_APPROVE` or moderator-verified `HUMAN_REVIEW`, plus a non-zero `receiptHash`. If a campaign is `FLAGGED` or `CANCELLED`, donors can call `claimRefund(...)` to recover their unspent pro-rata escrow balance safely under `nonReentrant` protection.

## Verified Surge Simulation: Network Cost & Latency Comparison

Deployment targets **Polygon PoS** (and **Polygon Amoy** testnet, `chainId: 80002`) based on Project AASTHA's verified surge simulation benchmarks:

| Network | Estimated Cost / Campaign Lifecycle | Finality / Consensus Notes | Recommended Role |
|---|---|---|---|
| **Polygon PoS (Primary Public Escrow)** | **BDT 0.54 – 0.67 / campaign** | Public donor auditability, EVM compatible, sub-cent gas per tx | Production public escrow & donor verification |
| **Arbitrum One (L2 Alternative)** | **BDT 5.51 – 6.30 / campaign** | Higher L1 data-availability overhead during disaster surges | Secondary EVM fallback |
| **Hyperledger Fabric (Consortium)** | **BDT 0 gas** | **0.65 – 0.72 s** Raft consensus finality (permissioned) | Hospital/NGO consortium audit log |

## Directory Structure

```text
blockchain/
├── contracts/
│   └── AasthaMilestoneEscrow.sol      # Core escrow, AI attestation, & Sybil benign-link registry
├── scripts/
│   └── deploy_polygon_amoy.js         # Deployment script for local Hardhat & Polygon Amoy (80002)
├── test/
│   └── AasthaMilestoneEscrow.test.js  # Mocha/Chai/Ethers v6 unit test suite
├── hardhat.config.js                  # Solidity 0.8.24 + Polygon PoS/Amoy network config
├── package.json                       # Hardhat scripts & dependencies
└── README.md
```

## Quickstart

```bash
cd blockchain
npm install

# Compile contract
npm run compile

# Run unit tests
npm test

# Deploy to local Hardhat network
npm run deploy:local

# Deploy to Polygon Amoy testnet (requires .env with POLYGON_AMOY_RPC_URL and DEPLOYER_PRIVATE_KEY)
npm run deploy:amoy
```

### Environment Variables (`.env`)

```dotenv
POLYGON_AMOY_RPC_URL=https://rpc-amoy.polygon.technology
POLYGON_POS_RPC_URL=https://polygon-rpc.com
DEPLOYER_PRIVATE_KEY=0x...
AASTHA_ADMIN_ADDRESS=0x...
AASTHA_AI_ORACLE_ADDRESS=0x...
AASTHA_MODERATOR_ADDRESS=0x...
POLYGONSCAN_API_KEY=...
```

## Spring Boot Backend Integration Notes

- Generate typed Java wrappers from `artifacts/contracts/AasthaMilestoneEscrow.sol/AasthaMilestoneEscrow.json` using **Web3j**.
- Validate outbound attestation payloads against `../integration/schemas/blockchain_attestation.schema.json` before submitting transactions.
- Map `POST /v2/triage/monce-tri` `triage_decision` strings to Solidity enum ordinals: `AUTO_APPROVE -> 1`, `HUMAN_REVIEW -> 2`, `AUTO_FLAG -> 3`.
