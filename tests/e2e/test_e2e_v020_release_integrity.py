"""End-to-end release integrity tests for Project AASTHA v0.2.0."""

from __future__ import annotations

import json
import py_compile
from pathlib import Path
import xml.etree.ElementTree as ET

import yaml

PACK_ROOT = Path(__file__).resolve().parents[2]


def test_zero_unpublished_papers_in_pack() -> None:
    forbidden_exts = {".tex", ".bib", ".cls", ".bst"}
    leaked = []
    for path in PACK_ROOT.rglob("*"):
        if not path.is_file():
            continue
        if path.suffix.lower() in forbidden_exts or path.suffix.lower() == ".pdf":
            leaked.append(str(path.relative_to(PACK_ROOT)))
    assert not leaked, f"Found forbidden paper artifacts in release pack: {leaked}"


def test_all_yaml_files_parse_cleanly() -> None:
    yaml_files = list(PACK_ROOT.rglob("*.yml")) + list(PACK_ROOT.rglob("*.yaml"))
    assert yaml_files, "Expected YAML files in release pack"
    for yf in yaml_files:
        with yf.open("r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        assert data is not None, f"Empty/invalid YAML: {yf}"


def test_all_json_files_parse_cleanly() -> None:
    json_files = list(PACK_ROOT.rglob("*.json"))
    assert json_files, "Expected JSON files in release pack"
    for jf in json_files:
        with jf.open("r", encoding="utf-8") as f:
            data = json.load(f)
        assert data is not None, f"Empty/invalid JSON: {jf}"


def test_all_python_files_compile_cleanly() -> None:
    py_files = list(PACK_ROOT.rglob("*.py"))
    assert py_files, "Expected Python files in release pack"
    for pf in py_files:
        py_compile.compile(str(pf), doraise=True)


def test_all_svg_files_parse_cleanly() -> None:
    svg_files = list(PACK_ROOT.rglob("*.svg"))
    for sf in svg_files:
        ET.parse(sf)


def test_required_v020_directories_present() -> None:
    expected_dirs = [
        "ml/src/aastha_ml",
        "ml/data/lexicons",
        "integration/api-contracts",
        "integration/schemas",
        "blockchain/contracts",
        "backend/spring-boot-gateway",
        "frontend/web-portal",
        "mobile/flutter-client",
        "database/migrations",
        "infra/docker",
        "infra/monitoring",
        ".github/workflows",
        "security/redteam",
        "benchmarks/surge_sim",
        "docs/architecture",
        "docs/compliance",
        "docs/hitl",
        "docs/project_management",
        "docs/demo",
        "docs/presentation",
    ]
    missing = [d for d in expected_dirs if not (PACK_ROOT / d).is_dir()]
    assert not missing, f"Missing expected v0.2.0 directories: {missing}"
