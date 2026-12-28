"""What an operator can see: one line of JSON in the log for each request, and numbers for Prometheus at /metrics.

Neither contains names, texts, payment numbers or campaign IDs. Who analyzed or erased which campaign is in the audit table.
"""
from __future__ import annotations

import json
import logging
import sys
from contextvars import ContextVar

from prometheus_client import (
    CONTENT_TYPE_LATEST,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)

CALLER: ContextVar[str] = ContextVar("caller", default="")  # who sent the current request, for the audit table
REQUESTS = Counter("aastha_requests_total", "Requests", ["path", "status"])
SECONDS = Histogram("aastha_request_seconds", "Time for an answer", ["path"], buckets=(.05, .1, .25, .5, 1, 2.5, 5, 10, 30, 60, 120))
ANALYSES = Counter("aastha_analyses_total", "Analyzed campaigns and posts", ["risk_level"])
CASES = Gauge("aastha_cases", "Known campaigns")
JOBS = Gauge("aastha_jobs", "Campaigns that wait for their analysis or are being analyzed")
JOB_WAIT = Gauge("aastha_job_wait_seconds", "Waiting time of the oldest campaign in the queue")
ALARM = Gauge("aastha_alarm", "1 if a person should look at it, see GET /v1/quality", ["code"])

log = logging.getLogger("aastha.requests")
if not log.handlers:
    log.addHandler(logging.StreamHandler(sys.stdout))
    log.setLevel(logging.INFO)
    log.propagate = False


def record(request_id: str, caller: str, method: str, path: str, status: int, seconds: float) -> None:
    REQUESTS.labels(path, status).inc()
    SECONDS.labels(path).observe(seconds)
    log.info(json.dumps({"request": request_id, "caller": caller, "method": method, "path": path, "status": status,
                         "ms": round(seconds * 1000)}))


def metrics() -> tuple[bytes, str]:
    return generate_latest(), CONTENT_TYPE_LATEST
