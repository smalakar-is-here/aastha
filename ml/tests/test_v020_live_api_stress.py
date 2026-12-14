"""500-Request Live FastAPI ASGI Stress & Integration Suite for Project AASTHA v0.2.0."""

from __future__ import annotations

import json
import random
import statistics
import sys
import time
from pathlib import Path

from fastapi.testclient import TestClient

PACK_ROOT = Path(__file__).resolve().parents[2]
ML_SRC = PACK_ROOT / "ml" / "src"
if str(ML_SRC) not in sys.path:
    sys.path.insert(0, str(ML_SRC))

from aastha_ml.api.app import app  # noqa: E402
from aastha_ml.risk.monce_tri import AttestationGuard  # noqa: E402

client = TestClient(app)
REPORT_PATH = PACK_ROOT / "ml" / "results" / "v020_api_stress_report.json"


def _percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    idx = min(len(s) - 1, max(0, int(round((p / 100.0) * (len(s) - 1)))))
    return round(s[idx], 4)


def test_500_live_api_requests_and_invariants() -> None:
    rng = random.Random(20261214)
    guard = AttestationGuard()
    latencies: dict[str, list[float]] = {
        "monce_tri": [],
        "cw_alg": [],
        "snr_gate": [],
        "health_sota": [],
    }
    sybil_blocked = 0
    sybil_total = 0
    monotonicity_violations = 0

    # 1) 200 live /v2/triage/monce-tri requests (including paired monotonicity & Sybil attacks)
    for i in range(100):
        script = "bangla" if i % 2 == 0 else "latin"
        base = {
            "campaign_id": f"CMP-STRESS-{i:03d}",
            "script": script,
            "document_reuse_score": round(rng.uniform(0.0, 0.7), 3),
            "payment_redirect_prob": round(rng.uniform(0.0, 0.7), 3),
            "ocr_mismatch_score": round(rng.uniform(0.0, 0.7), 3),
            "amount_inflation_score": round(rng.uniform(0.0, 0.7), 3),
            "benign_link_strength": 0.8 if i % 5 == 0 else 0.0,
        }
        if i % 5 == 0:
            sybil_total += 1
            base["attestation"] = {
                "campaign_id": base["campaign_id"],
                "linked_campaign_id": "CMP-BENIGN-001",
                "moderator_id": "mod_fake",
                "issued_at": "2026-12-14T12:00:00Z",
                "signature_hex": "0" * 64,
            }
        t0 = time.perf_counter()
        r1 = client.post("/v2/triage/monce-tri", json=base)
        latencies["monce_tri"].append((time.perf_counter() - t0) * 1000.0)
        assert r1.status_code == 200
        d1 = r1.json()
        if i % 5 == 0:
            assert d1["sybil_attack_blocked"] is True
            assert d1["benign_discount_applied"] == 0.0
            sybil_blocked += 1

        # Escalate positive fraud evidence -> risk score must NEVER decrease
        escalated = dict(base)
        escalated["document_reuse_score"] = min(1.0, base["document_reuse_score"] + 0.25)
        escalated["payment_redirect_prob"] = min(1.0, base["payment_redirect_prob"] + 0.25)
        t0 = time.perf_counter()
        r2 = client.post("/v2/triage/monce-tri", json=escalated)
        latencies["monce_tri"].append((time.perf_counter() - t0) * 1000.0)
        assert r2.status_code == 200
        d2 = r2.json()
        if d2["risk_score"] + 1e-12 < d1["risk_score"]:
            monotonicity_violations += 1

    assert monotonicity_violations == 0
    assert sybil_blocked == sybil_total and sybil_total == 20

    # Valid HMAC attestation check
    valid_att = guard.sign_benign_link_attestation(
        campaign_id="CMP-VALID-001",
        linked_campaign_id="CMP-HOSP-001",
        moderator_id="mod_dhaka_01",
        issued_at="2026-12-14T12:00:00Z",
    )
    rv = client.post(
        "/v2/triage/monce-tri",
        json={
            "campaign_id": "CMP-VALID-001",
            "script": "bangla",
            "document_reuse_score": 0.4,
            "benign_link_strength": 0.9,
            "attestation": valid_att.model_dump(),
        },
    )
    assert rv.status_code == 200
    assert rv.json()["benign_link_attestation_valid"] is True
    assert rv.json()["sybil_attack_blocked"] is False

    # 2) 150 live /v2/handwriting/cw-alg requests
    rx_pool = [
        ("Napa", 0.92),
        ("Napa Extr", 0.84),
        ("Seclo", 0.91),
        ("Sergel", 0.88),
        ("Monas", 0.86),
        ("Maxpro", 0.89),
        ("XyzUnknownDrug99", 0.72),
        ("???", 0.12),
    ]
    for i in range(150):
        raw_text, conf = rx_pool[i % len(rx_pool)]
        t0 = time.perf_counter()
        resp = client.post("/v2/handwriting/cw-alg", json={"raw_text": raw_text, "ocr_confidence": conf})
        latencies["cw_alg"].append((time.perf_counter() - t0) * 1000.0)
        assert resp.status_code == 200
        assert resp.json()["triage_decision"] in {"AUTO_ACCEPT_RX", "PHARMACIST_REVIEW", "REJECT_UNREADABLE"}

    # 3) 100 live /v2/case-linking/snr-gate requests
    for i in range(100):
        prob = 0.996 if i % 2 == 0 else 0.910
        t0 = time.perf_counter()
        resp = client.post(
            "/v2/case-linking/snr-gate",
            json={
                "predicted_relation": "payment_redirect",
                "predicted_prob": prob,
                "payment_redirect_min_prob": 0.994,
                "fast_mode": "single_t20",
            },
        )
        latencies["snr_gate"].append((time.perf_counter() - t0) * 1000.0)
        assert resp.status_code == 200
        assert resp.json()["accepted"] is (prob >= 0.994)

    # 4) 50 live /v2/health/sota requests
    for _ in range(50):
        t0 = time.perf_counter()
        resp = client.get("/v2/health/sota")
        latencies["health_sota"].append((time.perf_counter() - t0) * 1000.0)
        assert resp.status_code == 200
        assert resp.json()["service_version"] == "0.2.0"

    # 5) Malformed payload 422 validation check
    bad = client.post("/v2/triage/monce-tri", json={"campaign_id": "BAD", "document_reuse_score": 2.5})
    assert bad.status_code == 422

    total_requests = sum(len(v) for v in latencies.values())
    assert total_requests == 500

    report = {
        "total_requests": total_requests,
        "monotonicity_violations": monotonicity_violations,
        "sybil_attacks_tested": sybil_total,
        "sybil_attacks_blocked": sybil_blocked,
        "malformed_payload_422_verified": True,
        "latency_ms": {
            k: {
                "count": len(v),
                "mean": round(statistics.mean(v), 4),
                "p50": _percentile(v, 50),
                "p95": _percentile(v, 95),
                "p99": _percentile(v, 99),
            }
            for k, v in latencies.items()
        },
    }
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
