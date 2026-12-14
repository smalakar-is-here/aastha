#!/usr/bin/env python3
"""Cross-Stack Contract Alignment Auditor (OpenAPI 3.1 + JSON Schema + Java + TS + Dart)."""

from __future__ import annotations

import json
from pathlib import Path
import yaml

PACK_ROOT = Path(__file__).resolve().parents[2]


def main() -> None:
    openapi = yaml.safe_load((PACK_ROOT / "integration/api-contracts/openapi-v0.2.0.yaml").read_text(encoding="utf-8"))
    paths = set(openapi.get("paths", {}).keys())
    required_paths = {
        "/v2/triage/monce-tri",
        "/v2/handwriting/cw-alg",
        "/v2/case-linking/snr-gate",
        "/v2/health/sota",
    }
    assert required_paths.issubset(paths), f"Missing OpenAPI v2 paths: {required_paths - paths}"

    schema_files = sorted((PACK_ROOT / "integration/schemas").glob("*.json"))
    assert len(schema_files) >= 3
    for sf in schema_files:
        data = json.loads(sf.read_text(encoding="utf-8"))
        assert "$schema" in data and "properties" in data

    java_text = (PACK_ROOT / "backend/spring-boot-gateway/src/main/java/com/aastha/gateway/dto/MonceTriDtos.java").read_text(encoding="utf-8")
    ts_text = (PACK_ROOT / "frontend/web-portal/src/types/aastha-v020.ts").read_text(encoding="utf-8")
    dart_text = (PACK_ROOT / "mobile/flutter-client/lib/models/triage_models.dart").read_text(encoding="utf-8")

    triage_enums = ["AUTO_APPROVE", "HUMAN_REVIEW", "AUTO_FLAG"]
    for label, txt in [("Java", java_text), ("TypeScript", ts_text), ("Dart", dart_text)]:
        for enum_val in triage_enums:
            assert enum_val in txt, f"{label} missing {enum_val}"

    report = {
        "openapi_version": openapi.get("openapi"),
        "v2_endpoints_verified": sorted(required_paths),
        "json_schemas_verified": [s.name for s in schema_files],
        "cross_stack_enums_aligned": {"Java": True, "TypeScript": True, "Dart": True},
        "status": "PASS",
    }
    out = PACK_ROOT / "integration/tests/contract_alignment_report.json"
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("CROSS_STACK_CONTRACT_ALIGNMENT_PASS")


if __name__ == "__main__":
    main()
