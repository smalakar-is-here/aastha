# AASTHA Spring Boot Integration Gateway (`v0.2.0`)

> **Do not use this for the website.** Its `/v2` requests do not match the ML service. Use the client in `backend/src/main/java/com/aastha/backend/ml/` and [the guide](../../integration/ML_INTEGRATION_GUIDE.md).

Spring Boot 3.3 (Java 21, WebFlux) integration gateway for **Project AASTHA** (UIU CSE Software Engineering Lab — Group 7 / Team Anirban).

This service sits between the Next.js / mobile clients and the isolated FastAPI ML v0.2.0 container, providing:
- Reactive `WebClient` integration with `/v2/triage/monce-tri`, `/v2/handwriting/cw-alg`, `/v2/case-linking/snr-gate`, and `/v2/health/sota`.
- Resilience4j circuit-breaker protection with **fail-closed** fallbacks (routes to `HUMAN_REVIEW` / `requires_pharmacist_review: true` during ML outages).
- **HMAC-SHA256 benign-link attestation** (`HmacAttestationService`) to prevent Sybil fake-benign-link dilution attacks.
- Structured **Polygon Amoy escrow attestation logging** (`ESCROW_ATTESTATION_LOG`) for `ai_report_hash` and `TriageDecision` auditability without logging raw bKash/Nagad payment numbers.

---

## Prerequisites

- **Java 21** (Temurin / OpenJDK 21+)
- **Maven 3.9+**
- Running AASTHA FastAPI ML v0.2.0 service (defaults to `http://localhost:8000`)

## Configuration (Environment Variables)

| Variable | Default | Description |
| --- | --- | --- |
| `PORT` | `8080` | Gateway HTTP port |
| `AASTHA_ML_BASE_URL` | `http://localhost:8000` | Base URL of the FastAPI ML v0.2.0 service |
| `AASTHA_ML_CONNECT_TIMEOUT_MS` | `10000` | Upstream connect timeout (ms) |
| `AASTHA_ML_READ_TIMEOUT_MS` | `30000` | Upstream read timeout for triage/OCR calls (ms) |
| `AASTHA_ML_HEALTH_TIMEOUT_MS` | `5000` | Upstream timeout for health & SNR-gate probes (ms) |
| `AASTHA_HMAC_KEY` | *(dev placeholder)* | **Required in staging/prod**: shared HMAC-SHA256 secret for benign-link attestations |
| `AASTHA_HMAC_MAX_SKEW_SECONDS` | `300` | Allowed clock skew when validating attestation timestamps |
| `AASTHA_BLOCKCHAIN_NETWORK` | `polygon_amoy` | Target EVM network identifier |
| `AASTHA_BLOCKCHAIN_CHAIN_ID` | `80002` | Target EVM chain ID (`80002` = Polygon Amoy) |
| `POLYGON_AMOY_RPC_URL` | `https://rpc-amoy.polygon.technology` | Polygon Amoy JSON-RPC endpoint |
| `AASTHA_ESCROW_CONTRACT` | `0x000...000` | Deployed `AasthaMilestoneEscrow` contract address |

## Build & Run

```bash
cd backend/spring-boot-gateway

# Run unit tests (JUnit 5)
mvn test

# Start the gateway locally
export AASTHA_ML_BASE_URL="http://localhost:8000"
export AASTHA_HMAC_KEY="replace-with-a-strong-32-byte-secret"
mvn spring-boot:run
```

## Gateway REST Endpoints

| Method | Path | Upstream ML Endpoint | Purpose |
| --- | --- | --- | --- |
| `POST` | `/api/v2/campaigns/{id}/verify` | `POST /v2/triage/monce-tri` | Runs MONCE-Tri conformal triage and logs Polygon Amoy escrow attestation metadata |
| `POST` | `/api/v2/prescriptions/verify` | `POST /v2/handwriting/cw-alg` | Runs CW-ALG handwritten prescription OCR against the DGDA lexicon |
| `GET` | `/api/v2/health` | `GET /v2/health/sota` | Returns combined gateway status, circuit-breaker state, blockchain target, and ML SOTA health |
| `GET` | `/actuator/health` | — | Spring Boot Actuator liveness/readiness probe |

### Quick Smoke Checks

```bash
# Gateway + ML SOTA health
curl -s http://localhost:8080/api/v2/health | jq .

# Verify a campaign via MONCE-Tri
curl -s -X POST http://localhost:8080/api/v2/campaigns/CMP-2026-0812/verify \
  -H "Content-Type: application/json" \
  -H "X-Request-Id: req-local-001" \
  -d '{
    "category": "medical",
    "source": "aastha",
    "text": "Dhaka Medical College Hospital cardiac surgery appeal for BDT 220000.",
    "conformal_alpha": 0.1,
    "documents": []
  }' | jq .
```

## Project Layout

```text
backend/spring-boot-gateway/
├── pom.xml
├── README.md
└── src/
    ├── main/
    │   ├── java/com/aastha/gateway/
    │   │   ├── AasthaGatewayApplication.java
    │   │   ├── client/AasthaMlClient.java
    │   │   ├── controller/CampaignVerificationController.java
    │   │   ├── dto/MonceTriDtos.java
    │   │   └── service/HmacAttestationService.java
    │   └── resources/application.yml
    └── test/
        └── java/com/aastha/gateway/
            └── HmacAttestationServiceTest.java
```
