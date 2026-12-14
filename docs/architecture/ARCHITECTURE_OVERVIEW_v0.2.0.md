# Project AASTHA `v0.2.0` Software Architecture Overview

## End-to-End Component Flow
```mermaid
flowchart LR
    UI["Next.js 15 Web Portal / Flutter Mobile"] -->|"HTTPS / JSON"| GW["Spring Boot 3 Gateway + HmacAttestationService"]
    GW -->|"OpenAPI 3.1 / FastAPI /v2/*"| ML["AASTHA ML Service v0.2.0"]
    GW -->|"Flyway V1-V4"| DB[("PostgreSQL 16 + Redis 7")]
    GW -->|"AI Attestation Hash"| SC["AasthaMilestoneEscrow.sol (Polygon PoS / Fabric)"]
    ML -->|"Prometheus /metrics"| MON["Prometheus + Grafana Ops Dashboard"]
```

## Key `v0.2.0` Architectural Boundaries
1. **Client Tier (`frontend/web-portal/`, `mobile/flutter-client/`):** Strict TypeScript and Dart DTOs consuming Spring Boot `/api/v2/*` endpoints.
2. **Gateway Tier (`backend/spring-boot-gateway/`):** Reactive WebFlux gateway enforcing HMAC-SHA256 moderator benign-link signing and PII redaction before persistence or on-chain anchoring.
3. **ML Tier (`ml/src/aastha_ml/`):** Runs `MoNCE-Tri v3` (`0 / 100,000` monotonicity violations), `MondrianConformalTriage` ($\alpha = 0.03$, Bangla FPR `1.06%`, Latin FPR `1.43%`), `CW-ALG v3`, and `Matcher-XGBoost` SNR gate (`payment_redirect >= 0.994`, `471.72x` CPU speedup).
4. **Accountability Tier (`blockchain/`):** `AasthaMilestoneEscrow.sol` anchors salted AI report hashes and enforces milestone-gated disbursements or donor refunds.
