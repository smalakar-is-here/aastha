"""Project AASTHA v0.2.0 — Locust Load & Flood-Surge Stress Test.

Targets the four v0.2.0 SOTA FastAPI endpoints defined in
`integration/api-contracts/openapi-v0.2.0.yaml`:
  - POST /v2/triage/monce-tri
  - POST /v2/handwriting/cw-alg
  - POST /v2/case-linking/snr-gate
  - GET  /v2/health/sota

Usage (local Docker / FastAPI on port 8000):
    pip install locust
    locust -f locustfile.py --host http://localhost:8000

Headless flood-surge stress test (50 concurrent users, 5 minutes):
    locust -f locustfile.py --host http://localhost:8000 \\
        --headless -u 50 -r 10 -t 5m --csv=surge_results

With staged FloodSurgeLoadShape (ramp -> 1,000/day steady -> 10x burst -> cooldown):
    locust -f locustfile.py --host http://localhost:8000 --headless

UIU CSE Software Engineering Lab — Group 7 (Team Anirban)
Release: v0.2.0 (2026-12-14)
"""

from __future__ import annotations

import itertools
import random
import uuid
from typing import Any, Dict, Optional, Tuple

from locust import HttpUser, LoadTestShape, between, task

# Minimal valid 1x1 PNG (base64) for lightweight CW-ALG payload testing
SAMPLE_RX_PNG_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)

_CAMPAIGN_COUNTER = itertools.count(1000)

_BANGLA_APPEALS = [
    "ঢাকা মেডিকেল কলেজ হাসপাতালে আমার মায়ের ওপেন হার্ট সার্জারির জন্য ২,২০,০০০ টাকা প্রয়োজন। সব কাগজপত্র সংযুক্ত করা হয়েছে।",
    "সিলেট ও সুনামগঞ্জ বন্যায় ক্ষতিগ্রস্ত ৩৫টি পরিবারের জরুরি খাদ্য ও ওষুধের জন্য ১,৮০,০০০ টাকা প্রয়োজন।",
    "চট্টগ্রাম মেডিকেল কলেজ হাসপাতালে আমার বাবার কিডনি ডায়ালাইসিসের জন্য ১,৫০,০০০ টাকা প্রয়োজন।",
]

_ENGLISH_APPEALS = [
    "Urgent medical aid needed at Dhaka Medical College Hospital for mitral valve surgery (BDT 220,000). Cost estimate attached.",
    "Emergency flood relief appeal for 40 displaced families in Kurigram requiring dry food, ORS, and water purification tablets.",
    "Pediatric leukemia chemotherapy support at BSMMU Dhaka. Hospital prescription and cost estimate verified.",
]


def _trace_headers() -> Dict[str, str]:
    req_id = str(uuid.uuid4())
    return {
        "Content-Type": "application/json",
        "X-Request-Id": req_id,
        "X-Correlation-Id": f"aastha-surge-{req_id[:8]}",
    }


def _next_campaign_id(prefix: str = "CMP-2026-SURGE") -> str:
    return f"{prefix}-{next(_CAMPAIGN_COUNTER)}"


class AasthaV020SurgeUser(HttpUser):
    """Simulates Spring Boot backend traffic hitting the Aastha ML v0.2.0 FastAPI service."""

    wait_time = between(0.2, 1.0)

    @task(5)
    def triage_monce_tri(self) -> None:
        """POST /v2/triage/monce-tri — MoNCE-Tri v3 + Mondrian alpha=3% 3-way conformal triage."""
        cid = _next_campaign_id("CMP-2026-TRI")
        is_bangla = random.random() < 0.60
        is_suspicious = random.random() < 0.15
        category = random.choice(["medical", "disaster", "personal"])

        if is_suspicious:
            modality_signals = {
                "claim_doc_consistency": round(random.uniform(0.15, 0.45), 3),
                "visual_reuse_score": round(random.uniform(0.70, 0.98), 3),
                "graph_sybil_risk": round(random.uniform(0.65, 0.95), 3),
                "rx_lexicon_confidence": round(random.uniform(0.25, 0.55), 3),
            }
        else:
            modality_signals = {
                "claim_doc_consistency": round(random.uniform(0.85, 0.99), 3),
                "visual_reuse_score": round(random.uniform(0.00, 0.08), 3),
                "graph_sybil_risk": round(random.uniform(0.01, 0.10), 3),
                "rx_lexicon_confidence": round(random.uniform(0.82, 0.97), 3),
            }

        payload: Dict[str, Any] = {
            "campaign_id": cid,
            "category": category,
            "source": "aastha",
            "text": random.choice(_BANGLA_APPEALS if is_bangla else _ENGLISH_APPEALS),
            "payment_number": f"017{random.randint(10000000, 99999999)}",
            "conformal_alpha": 0.03,
            "documents": [
                {
                    "doc_id": f"DOC-{cid}",
                    "doc_type": "cost_estimate",
                    "text": (
                        "Dhaka Medical College Hospital. Estimated Cost: BDT 220000. "
                        "Date: 2026-12-14."
                    ),
                }
            ],
            "images": [],
            "modality_signals": modality_signals,
        }

        with self.client.post(
            "/v2/triage/monce-tri",
            json=payload,
            headers=_trace_headers(),
            name="POST /v2/triage/monce-tri",
            catch_response=True,
        ) as resp:
            if resp.status_code != 200:
                resp.failure(f"HTTP {resp.status_code}: {resp.text[:160]}")
                return
            try:
                body = resp.json()
            except ValueError as exc:
                resp.failure(f"Invalid JSON: {exc}")
                return
            if body.get("triage_decision") not in {"AUTO_APPROVE", "HUMAN_REVIEW", "AUTO_FLAG"}:
                resp.failure(f"Unexpected triage_decision: {body.get('triage_decision')}")
            elif not body.get("ai_report_hash"):
                resp.failure("Missing ai_report_hash in MONCE-Tri response")
            else:
                resp.success()

    @task(3)
    def case_linking_snr_gate(self) -> None:
        """POST /v2/case-linking/snr-gate — Matcher Fast-Path + SNR Gate & Sybil defense."""
        cid = _next_campaign_id("CMP-2026-SNR")
        sybil_probe = random.random() < 0.25

        candidate_links = [
            {
                "target_campaign_id": f"CMP-2026-RING-{random.randint(1, 50):02d}",
                "relation": "payment_shared" if sybil_probe else "same_case_consistent",
                "raw_similarity": round(random.uniform(0.92, 0.999), 4),
                "shared_attributes": ["phone_hmac", "image_phash"] if sybil_probe else ["hospital"],
                "benign_link_attested": not sybil_probe,
                "onchain_link_hash": None
                if sybil_probe
                else "0x" + ("ab" * 32),
            }
        ]
        if sybil_probe:
            # Inject an unattested fake-benign decoy link to stress-test Sybil defense
            candidate_links.append(
                {
                    "target_campaign_id": f"CMP-2026-DECOY-{random.randint(1, 50):02d}",
                    "relation": "same_case_consistent",
                    "raw_similarity": round(random.uniform(0.80, 0.90), 3),
                    "shared_attributes": ["hospital"],
                    "benign_link_attested": False,
                    "onchain_link_hash": None,
                }
            )

        payload: Dict[str, Any] = {
            "campaign_id": cid,
            "snr_threshold": 1.5,
            "require_onchain_benign_attestation": True,
            "candidate_links": candidate_links,
        }

        with self.client.post(
            "/v2/case-linking/snr-gate",
            json=payload,
            headers=_trace_headers(),
            name="POST /v2/case-linking/snr-gate",
            catch_response=True,
        ) as resp:
            if resp.status_code != 200:
                resp.failure(f"HTTP {resp.status_code}: {resp.text[:160]}")
                return
            try:
                body = resp.json()
            except ValueError as exc:
                resp.failure(f"Invalid JSON: {exc}")
                return
            if "gate_decision" not in body or "effective_graph_risk" not in body:
                resp.failure("Missing gate_decision or effective_graph_risk")
            else:
                resp.success()

    @task(2)
    def handwriting_cw_alg(self) -> None:
        """POST /v2/handwriting/cw-alg — CW-ALG v3 DGDA prescription OCR."""
        doc_id = _next_campaign_id("RX-2026")
        payload: Dict[str, Any] = {
            "doc_id": doc_id,
            "mode": random.choice(["page", "word"]),
            "image_b64": SAMPLE_RX_PNG_B64,
            "lexicon_scope": "dgda_bd_2026",
            "min_confidence": 0.65,
            "adaptive_lambda": True,
        }

        with self.client.post(
            "/v2/handwriting/cw-alg",
            json=payload,
            headers=_trace_headers(),
            name="POST /v2/handwriting/cw-alg",
            catch_response=True,
        ) as resp:
            if resp.status_code != 200:
                resp.failure(f"HTTP {resp.status_code}: {resp.text[:160]}")
                return
            try:
                body = resp.json()
            except ValueError as exc:
                resp.failure(f"Invalid JSON: {exc}")
                return
            if "overall_confidence" not in body or "requires_pharmacist_review" not in body:
                resp.failure("Missing overall_confidence or requires_pharmacist_review")
            else:
                resp.success()

    @task(1)
    def health_sota(self) -> None:
        """GET /v2/health/sota — SOTA subsystem readiness probe."""
        with self.client.get(
            "/v2/health/sota",
            headers=_trace_headers(),
            name="GET /v2/health/sota",
            catch_response=True,
        ) as resp:
            if resp.status_code != 200:
                resp.failure(f"HTTP {resp.status_code}: {resp.text[:160]}")
                return
            try:
                body = resp.json()
            except ValueError as exc:
                resp.failure(f"Invalid JSON: {exc}")
                return
            if body.get("status") != "ok":
                resp.failure(f"Unhealthy SOTA status: {body.get('status')}")
            else:
                resp.success()


class FloodSurgeLoadShape(LoadTestShape):
    """Staged flood-surge stress profile (5 minutes total).

    Stage 1 (0-60s):   Warm-up (10 users)
    Stage 2 (60-150s): 1,000/day flood-surge equivalent + API concurrency (30 users)
    Stage 3 (150-240s): Peak disaster burst / 10x flash spike (80 users)
    Stage 4 (240-300s): Post-peak recovery cooldown (15 users)
    """

    stages = [
        {"duration": 60, "users": 10, "spawn_rate": 2},
        {"duration": 150, "users": 30, "spawn_rate": 5},
        {"duration": 240, "users": 80, "spawn_rate": 10},
        {"duration": 300, "users": 15, "spawn_rate": 5},
    ]

    def tick(self) -> Optional[Tuple[int, float]]:
        run_time = self.get_run_time()
        for stage in self.stages:
            if run_time < stage["duration"]:
                return (stage["users"], stage["spawn_rate"])
        return None
