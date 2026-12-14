#!/usr/bin/env python3
"""Project AASTHA v0.2.0 — One-Command Master QA Runner.

Automatically discovers and executes all v0.2.0 verification scripts and pytest
suites inside the release pack, prints a crisp pass/fail summary table with
elapsed time per suite, and exits with code 0 ONLY if 100% of suites pass.

Usage:
    python3 scripts/run_all_v020_checks.py
    python3 scripts/run_all_v020_checks.py --verbose
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import List, Sequence

REPO_ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class SuiteSpec:
    suite_id: str
    rel_path: str
    category: str
    runner: str  # "pytest" or "python"


@dataclass
class SuiteResult:
    spec: SuiteSpec
    passed: bool
    exit_code: int
    elapsed_sec: float
    summary: str
    stdout: str
    stderr: str


CANONICAL_SUITES: Sequence[SuiteSpec] = (
    SuiteSpec("TS-01", "ml/tests/test_v020_sota_engine.py", "ML Unit & API", "pytest"),
    SuiteSpec("TS-02", "tests/e2e/test_e2e_v020_release_integrity.py", "E2E Integrity", "pytest"),
    SuiteSpec("TS-03", "security/redteam/sybil_attack_regression_suite.py", "Security (Sybil)", "python"),
    SuiteSpec("TS-04", "security/redteam/monotonicity_fuzz_tester.py", "Security (Fuzz)", "python"),
    SuiteSpec("TS-05", "ml/data/lexicons/validate_lexicon.py", "Lexicon Data", "python"),
    SuiteSpec("TS-06", "docs/compliance/nid_and_rx_privacy_guard.py", "BD PII Privacy", "python"),
    SuiteSpec("TS-07", "docs/hitl/conformal_threshold_calibrator.py", "HITL Conformal", "python"),
    SuiteSpec("TS-08", "benchmarks/surge_sim/run_surge_benchmark_v020.py", "Surge Benchmark", "python"),
)


def discover_suites(repo_root: Path) -> List[SuiteSpec]:
    """Return canonical v0.2.0 suites plus any extra discovered pytest files."""
    suites: List[SuiteSpec] = list(CANONICAL_SUITES)
    seen = {Path(s.rel_path).as_posix() for s in suites}

    extra_idx = len(suites) + 1
    for search_dir in (repo_root / "ml" / "tests", repo_root / "tests"):
        if not search_dir.is_dir():
            continue
        for candidate in sorted(search_dir.rglob("test_*.py")):
            rel = candidate.relative_to(repo_root).as_posix()
            if rel not in seen:
                seen.add(rel)
                suites.append(
                    SuiteSpec(
                        suite_id=f"TS-{extra_idx:02d}",
                        rel_path=rel,
                        category="Discovered Pytest",
                        runner="pytest",
                    )
                )
                extra_idx += 1
    return suites


def _extract_summary(spec: SuiteSpec, stdout: str, stderr: str, exit_code: int) -> str:
    combined = (stdout + "\n" + stderr).strip()
    if exit_code != 0:
        lines = [ln.strip() for ln in combined.splitlines() if ln.strip()]
        return (lines[-1][:54] + "...") if lines and len(lines[-1]) > 57 else (lines[-1] if lines else f"exit={exit_code}")

    if spec.runner == "pytest":
        m = re.search(r"(\d+\s+passed[^\n]*)", combined)
        if m:
            return m.group(1).strip()

    for line in reversed(combined.splitlines()):
        stripped = line.strip()
        if any(tok in stripped.upper() for tok in ("PASS", "PASSED", "OK", "VERDICT", "0 VIOLATIONS")):
            return stripped[:57]

    lines = [ln.strip() for ln in combined.splitlines() if ln.strip()]
    return lines[-1][:57] if lines else "OK"


def run_suite(spec: SuiteSpec, repo_root: Path, env: dict[str, str], timeout_sec: int) -> SuiteResult:
    target = repo_root / spec.rel_path
    if not target.is_file():
        return SuiteResult(
            spec=spec,
            passed=False,
            exit_code=127,
            elapsed_sec=0.0,
            summary="FILE NOT FOUND",
            stdout="",
            stderr=f"Missing suite file: {target}",
        )

    if spec.runner == "pytest":
        cmd = [sys.executable, "-m", "pytest", "-q", str(target)]
    else:
        cmd = [sys.executable, str(target)]

    t0 = time.perf_counter()
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(repo_root),
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout_sec,
            check=False,
        )
        elapsed = time.perf_counter() - t0
        passed = proc.returncode == 0
        summary = _extract_summary(spec, proc.stdout, proc.stderr, proc.returncode)
        return SuiteResult(
            spec=spec,
            passed=passed,
            exit_code=proc.returncode,
            elapsed_sec=elapsed,
            summary=summary,
            stdout=proc.stdout,
            stderr=proc.stderr,
        )
    except subprocess.TimeoutExpired as exc:
        elapsed = time.perf_counter() - t0
        out = exc.stdout.decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        err = exc.stderr.decode("utf-8", errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        return SuiteResult(
            spec=spec,
            passed=False,
            exit_code=124,
            elapsed_sec=elapsed,
            summary=f"TIMEOUT after {timeout_sec}s",
            stdout=out,
            stderr=err,
        )


def print_summary_table(results: Sequence[SuiteResult], total_elapsed: float) -> None:
    headers = ("ID", "Suite", "Category", "Runner", "Status", "Time (s)", "Exit")
    rows = [
        (
            r.spec.suite_id,
            r.spec.rel_path,
            r.spec.category,
            r.spec.runner,
            "PASS" if r.passed else "FAIL",
            f"{r.elapsed_sec:.3f}",
            str(r.exit_code),
        )
        for r in results
    ]

    widths = [
        max(len(headers[i]), max((len(row[i]) for row in rows), default=0))
        for i in range(len(headers))
    ]

    def fmt_row(cols: Sequence[str]) -> str:
        parts = []
        for idx, (col, w) in enumerate(zip(cols, widths)):
            if idx in (5, 6):
                parts.append(col.rjust(w))
            else:
                parts.append(col.ljust(w))
        return "| " + " | ".join(parts) + " |"

    sep = "+-" + "-+-".join("-" * w for w in widths) + "-+"

    print("=" * len(sep))
    print("PROJECT AASTHA v0.2.0 — MASTER QA AUTOMATED VERIFICATION SUMMARY")
    print("=" * len(sep))
    print(sep)
    print(fmt_row(headers))
    print(sep)
    for row in rows:
        print(fmt_row(row))
    print(sep)

    passed_count = sum(1 for r in results if r.passed)
    failed_count = len(results) - passed_count
    verdict = "100% PASS (RELEASE GATE OPEN)" if failed_count == 0 and len(results) > 0 else "FAIL (RELEASE GATE BLOCKED)"
    print(
        f"Total Suites: {len(results)} | Passed: {passed_count} | Failed: {failed_count} | "
        f"Total Elapsed: {total_elapsed:.3f}s | Verdict: {verdict}"
    )
    print("=" * len(sep))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run all Project AASTHA v0.2.0 QA verification suites.")
    parser.add_argument("-v", "--verbose", action="store_true", help="Print full output of every suite.")
    parser.add_argument("--fail-fast", action="store_true", help="Stop immediately on first failed suite.")
    parser.add_argument("--timeout", type=int, default=120, help="Per-suite timeout in seconds (default: 120).")
    args = parser.parse_args(argv)

    env = os.environ.copy()
    ml_src = str(REPO_ROOT / "ml" / "src")
    existing_pp = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = f"{ml_src}{os.pathsep}{existing_pp}" if existing_pp else ml_src
    env.setdefault("PYTHONUNBUFFERED", "1")

    suites = discover_suites(REPO_ROOT)
    results: List[SuiteResult] = []
    wall_t0 = time.perf_counter()

    for spec in suites:
        res = run_suite(spec, REPO_ROOT, env, timeout_sec=args.timeout)
        results.append(res)
        if args.verbose or not res.passed:
            print(f"\n--- [{spec.suite_id}] {spec.rel_path} (exit={res.exit_code}, {res.elapsed_sec:.3f}s) ---")
            if res.stdout.strip():
                print(res.stdout.rstrip())
            if res.stderr.strip():
                print(res.stderr.rstrip(), file=sys.stderr)
        if args.fail_fast and not res.passed:
            break

    total_elapsed = time.perf_counter() - wall_t0
    print_summary_table(results, total_elapsed)

    all_passed = len(results) == len(suites) and all(r.passed for r in results)
    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
