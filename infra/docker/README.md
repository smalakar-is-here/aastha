# Project AASTHA v0.2.0 — Docker & Staging Orchestration (`infra/docker/`)

> **Prototype of 0.2.0, do not use it.** It starts the old gateway, which does not fit the ML service. To run ML service 0.6.0 with database, backup and HTTPS use [`ml/docker-compose.yml`](../../ml/docker-compose.yml); see [the guide](../../integration/ML_INTEGRATION_GUIDE.md).

Container orchestration stack for **Project AASTHA v0.2.0** (UIU CSE Software Engineering Lab, Group 7 / Team Anirban). Spins up the full local and staging environment on a single shared bridge network (`aastha-v020-net`) with healthchecks, offline/CPU/MIG-safe ML serving, and built-in Prometheus + Grafana observability.

## Services & Ports

| Service | Image / Build | Host Port | Healthcheck | Purpose |
|---|---|---|---|---|
| `postgres` | `postgres:16-alpine` | `5432` | `pg_isready` | Relational store for campaigns, audit trail, and HITL decisions |
| `redis` | `redis:7-alpine` | `6379` | `redis-cli ping` | Rate limiting, graph cache, and session state |
| `aastha-ml-v020` | `Dockerfile.ml.v020` | `8000` | `GET /v2/health/sota` | FastAPI ML engine (`MoNCE-Tri v3`, `CW-ALG v3`, `SNR Gate`, `HMAC Sybil Guard`) |
| `aastha-gateway` | `aastha-gateway:0.2.0` | `8080` | `GET /actuator/health` | Spring Boot API gateway & Polygon Amoy escrow bridge |
| `aastha-web` | `aastha-web:0.2.0` | `3000` | `GET /` | Next.js donor & verifier web portal |
| `prometheus` | `prom/prometheus:v2.55.1` | `9090` | `GET /-/healthy` | Scrapes ML (`/metrics`) and Gateway (`/actuator/prometheus`) |
| `grafana` | `grafana/grafana:11.3.0` | `3001` | `GET /api/health` | Dashboards pre-wired to Prometheus datasource |

## Quick Start

1. **Create your local environment file** from the template and replace placeholder secrets:
   ```bash
   cd infra/docker
   cp .env.example .env
   # Edit .env: set AASTHA_HMAC_SECRET, POSTGRES_PASSWORD, GRAFANA_ADMIN_PASSWORD,
   # POLYGON_AMOY_RPC_URL, and AASTHA_ESCROW_CONTRACT_ADDRESS
   ```

2. **Validate contracts and launch the stack**:
   ```bash
   make validate-contracts
   make up
   ```

3. **Verify endpoints**:
   - ML Swagger UI (`/v1/*` & `/v2/*`): `http://localhost:8000/docs`
   - ML SOTA Healthcheck: `http://localhost:8000/v2/health/sota`
   - Gateway Health: `http://localhost:8080/actuator/health`
   - Web Portal: `http://localhost:3000`
   - Prometheus: `http://localhost:9090`
   - Grafana: `http://localhost:3001`

## Makefile Targets

| Target | Command Summary |
|---|---|
| `make up` | Build and start the full v0.2.0 stack in detached mode |
| `make down` | Stop and remove containers, networks, and orphans |
| `make test-ml` | Run the ML `pytest` suite inside `aastha-ml-v020` |
| `make validate-contracts` | Parse-validate `docker-compose.v020.yml`, `openapi-v0.2.0.yaml`, and all JSON Schemas |
| `make surge-bench` | Run a concurrent HTTP burst (`SURGE_REQS=50`, `SURGE_CONC=10`) against `/v2/health/sota` and report p50/p95/max latency |
| `make logs` | Follow combined container logs (`--tail=100`) |

## Key Design Notes

- **CPU & MIG-Safe Offline ML Image (`Dockerfile.ml.v020`)**: Multi-stage `python:3.11-slim` build installing `xgboost-cpu` (no CUDA/NCCL runtime bloat), running as unprivileged user `aastha` (`10001:10001`), with `USE_HUB_KERNELS=NO`, `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`, and `CUDA_VISIBLE_DEVICES=""` enforced by default.
- **Triage & Gate Defaults**: Configured via `.env` with `CONFORMAL_ALPHA=0.03` (Mondrian 3-Way HITL) and `SNR_PAYMENT_REDIRECT_THRESHOLD=0.994` (Matcher-XGBoost SNR Gate). All ML triage outputs are human-in-the-loop review signals and never auto-reject a campaign.
- **Zero Extra Config Files**: Prometheus scrape targets and the Grafana Prometheus datasource are embedded via Docker Compose `configs` inside `docker-compose.v020.yml` (requires Docker Compose v2.23+).
- **Staging Security Checklist**: Rotate `AASTHA_HMAC_SECRET` (`openssl rand -hex 32`), `POSTGRES_PASSWORD`, and `GRAFANA_ADMIN_PASSWORD`, mount `ml/models` read-only (`:ro`), and keep `.env` out of Git.
