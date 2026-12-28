# Project AASTHA `v0.2.0` — Observability & Telemetry Stack

> **Prototype of 0.2.0, do not use it.** The service does not have the numbers listed here, so these dashboards and alarms stay empty. Version 0.6.0 gives `aastha_requests_total`, `aastha_request_seconds`, `aastha_analyses_total` and `aastha_cases` at `/metrics`; see [the guide](../../integration/ML_INTEGRATION_GUIDE.md).

**Maintainer:** UIU CSE Software Engineering Lab — Group 7 (Team Anirban)
**Release:** `v0.2.0` (2026-12-14)
**Scope:** Production Prometheus scraping, alerting rules, and Grafana operations dashboard for `aastha-ml-v020` and `aastha-gateway`.

## Directory Layout

```text
infra/monitoring/
├── prometheus.yml                                  # Scrape configs & rule mounts
├── alert_rules_aastha.yml                          # Recording rules + 5 production alerts
├── grafana/
│   └── dashboards/
│       └── aastha_v020_sota_ops.json               # Grafana v0.2.0 operations dashboard
└── README.md                                       # Setup, metric contracts & runbooks
```

## Scrape Targets

| Job Name | Target | Path | Interval | Role |
|---|---|---|---|---|
| `aastha-ml-v020` | `aastha-ml-v020:8000` | `/metrics` | `15s` | FastAPI ML engine (`MoNCE-Tri v3`, Mondrian triage, HMAC Sybil Guard, Matcher SNR Gate, CW-ALG v3) |
| `aastha-gateway` | `aastha-gateway:8080` | `/actuator/prometheus` | `15s` | Spring Boot gateway (HITL review queue & Polygon PoS `AasthaMilestoneEscrow` relay) |
| `prometheus` | `localhost:9090` | `/metrics` | `30s` | Prometheus self-telemetry |

## Metric Contracts

### `aastha-ml-v020` (`/metrics`)
- `aastha_monce_monotonicity_violations_total` *(Counter)*: Positive monotonicity invariant breaches (must remain `0`).
- `aastha_mondrian_triage_decisions_total{tier, script}` *(Counter)*: 3-Way Conformal Triage counts (`tier`: `auto_clear`, `human_review`, `auto_flag`; `script`: `bn`, `latin`).
- `aastha_mondrian_false_positives_total{script}` & `aastha_mondrian_clean_campaigns_total{script}` *(Counters)*: Clean campaign false-positive tracking for cross-script parity.
- `aastha_sybil_forged_attestations_blocked_total{reason}` *(Counter)*: Blocked forged/unattested benign links (`reason`: `invalid_hmac`, `unattested_link`, `replay`).
- `aastha_matcher_snr_gate_duration_seconds_bucket` *(Histogram)*: `Single_T20` + `MonoLogReg` Matcher SNR Gate latency (`payment_redirect >= 0.994`; v0.2.0 verified p50 baseline `0.0644 ms`).
- `aastha_ml_inference_duration_seconds_bucket{endpoint}` *(Histogram)*: End-to-end `/v2/*` ML inference latency.

### `aastha-gateway` (`/actuator/prometheus`)
- `aastha_hitl_queue_oldest_wait_seconds` *(Gauge)* & `aastha_hitl_queue_wait_seconds_bucket` *(Histogram)*: Human-in-the-Loop verification queue wait times.
- `aastha_escrow_polygon_tx_total{network="polygon_pos", operation, status}` *(Counter)*: Polygon PoS `AasthaMilestoneEscrow` throughput (`deposit`, `milestone_release`, `attestation_anchor`, `refund`).

## Alerting Rules & Runbooks (`alert_rules_aastha.yml`)

| Alert | Severity | Condition | Hold (`for`) | Action / Runbook |
|---|---|---|---|---|
| `MonotonicityViolationDetected` | `critical` | `increase(aastha_monce_monotonicity_violations_total[5m]) > 0` | `0m` | Immediate P1 page. Freeze model promotion, verify `MoNCE-Tri v3` artifact checksum, and inspect monotonic feature constraints. |
| `ScriptFprParityDrift` | `warning` | `abs(FPR(bn) - FPR(latin)) > 1.5 pp` (1h window) | `15m` | Re-audit Mondrian ($\alpha=3\%$) conformal quantiles per script stratum (`bn` vs. `latin`; v0.2.0 baseline `-0.26 pp`). |
| `SybilForgedAttestationSpike` | `critical` | `> 10 blocks/min` (5m rate) or `>= 25 blocks` (15m) | `2m` | Inspect `AASTHA_HMAC_KEY` integrity, rate-limit offending submitter IPs/accounts at `aastha-gateway`, and audit case-graph edges. |
| `HitlQueueWaitHigh` | `warning` | Max oldest wait `> 900s` (15m) or p95 wait `> 900s` | `5m` | Alert moderator shift lead, check for upstream `auto_flag` burst, and scale human verifier coverage. |
| `MlLatencyP99Degraded` | `warning` | Endpoint p99 latency `> 250ms` (5m window) | `5m` | Check CPU saturation on `aastha-ml-v020`, verify Matcher SNR Gate fast-path is active, and inspect TrOCR batch queue depth. |

## Grafana Dashboard (`grafana/dashboards/aastha_v020_sota_ops.json`)

The dashboard (`uid: aastha-v020-sota-ops`, timezone `Asia/Dhaka`, 15s auto-refresh) provides:
1. **Executive Safety & SLA Health Row:** Monotonicity Violations stat, Bangla vs. Latin FPR Gap (pp), Sybil Attack Blocks (1h), Matcher SNR Gate p50 Latency, and HITL Queue Max Wait.
2. **Mondrian 3-Way Conformal Triage & Cross-Script Fairness Row:** Stacked 3-Way Conformal Triage split (`auto_clear` / `human_review` / `auto_flag`) and Bangla vs. Latin FPR parity time series.
3. **Sybil Defense & Matcher SNR Gate Performance Row:** HMAC-SHA256 Sybil Attack Blocks by reason and Matcher SNR Gate p50/p95 latency (ms).
4. **Polygon PoS Escrow Throughput & ML SLOs Row:** Polygon PoS `AasthaMilestoneEscrow` transaction throughput (tx/min) and `/v2/*` ML inference p99 latency vs. 250ms SLO.

### Import / Provisioning
- **UI Import:** Grafana → Dashboards → Import → upload `grafana/dashboards/aastha_v020_sota_ops.json` and bind `DS_PROMETHEUS` to your Prometheus datasource.
- **File Provisioning:** Mount `infra/monitoring/grafana/dashboards/` into `/var/lib/grafana/dashboards/aastha/` with a standard Grafana dashboard provider YAML.

## Validation Commands

```bash
# Validate YAML and JSON syntax with Python
python3 -c 'import yaml, json; yaml.safe_load(open("prometheus.yml")); yaml.safe_load(open("alert_rules_aastha.yml")); json.load(open("grafana/dashboards/aastha_v020_sota_ops.json")); print("ALL VALID")'

# Optional: validate with Prometheus promtool (if installed)
promtool check config prometheus.yml
promtool check rules alert_rules_aastha.yml
```
