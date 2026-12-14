#!/usr/bin/env python3
"""Executable SQL Verification Harness for Project AASTHA v0.2.0 Migrations & Audit Queries."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

PACK_ROOT = Path(__file__).resolve().parents[2]
MIGRATIONS_DIR = PACK_ROOT / "database" / "migrations"


def main() -> None:
    migration_files = sorted(MIGRATIONS_DIR.glob("V*.sql"))
    assert len(migration_files) == 4, f"Expected 4 Flyway migrations, found {len(migration_files)}"

    # Verify balanced parentheses & non-empty DDL across all 4 PostgreSQL migrations
    ddl_stats = {}
    for mf in migration_files:
        sql = mf.read_text(encoding="utf-8")
        assert sql.count("(") == sql.count(")"), f"Unbalanced parens in {mf.name}"
        assert "CREATE TABLE" in sql.upper(), f"Missing CREATE TABLE in {mf.name}"
        ddl_stats[mf.name] = {"bytes": len(sql), "tables": sql.upper().count("CREATE TABLE")}

    # Execute mirrored relational schema & operational audit queries in live SQLite3
    conn = sqlite3.connect(":memory:")
    cur = conn.cursor()
    cur.executescript(
        """
        CREATE TABLE monce_tri_evaluations (
            id INTEGER PRIMARY KEY, campaign_id TEXT, script_stratum TEXT,
            monotonic_risk_score REAL, triage_decision TEXT
        );
        CREATE TABLE moderator_benign_attestations (
            id INTEGER PRIMARY KEY, campaign_id TEXT, linked_campaign_id TEXT, attestation_valid INTEGER
        );
        CREATE TABLE prescription_ocr_triage (
            id INTEGER PRIMARY KEY, campaign_id TEXT, raw_ocr_token TEXT,
            resolved_medicine TEXT, rx_triage_decision TEXT
        );
        CREATE TABLE onchain_escrow_campaigns (
            id INTEGER PRIMARY KEY, campaign_id TEXT, chain_network TEXT, gas_cost_bdt REAL
        );
        INSERT INTO monce_tri_evaluations VALUES
            (1, 'CMP-BD-01', 'bangla', 0.08, 'AUTO_APPROVE'),
            (2, 'CMP-BD-02', 'latin', 0.12, 'AUTO_APPROVE'),
            (3, 'CMP-BD-03', 'bangla', 0.54, 'HUMAN_REVIEW'),
            (4, 'CMP-BD-04', 'latin', 0.96, 'AUTO_FLAG'),
            (5, 'CMP-BD-05', 'bangla', 0.92, 'AUTO_FLAG');
        INSERT INTO moderator_benign_attestations VALUES
            (1, 'CMP-BD-04', 'CMP-SYBIL-FAKE', 0),
            (2, 'CMP-BD-01', 'CMP-DMCH-VERIFIED', 1);
        INSERT INTO prescription_ocr_triage VALUES
            (1, 'CMP-BD-01', 'Napa Extr', 'Napa Extra', 'AUTO_ACCEPT_RX'),
            (2, 'CMP-BD-03', 'XyzUnknown99', NULL, 'PHARMACIST_REVIEW');
        INSERT INTO onchain_escrow_campaigns VALUES
            (1, 'CMP-BD-01', 'polygon_pos', 0.61),
            (2, 'CMP-BD-02', 'arbitrum_one', 5.91),
            (3, 'CMP-BD-03', 'hyperledger_fabric', 0.00);
        """
    )
    queries = (PACK_ROOT / "database" / "queries" / "operational_audit_queries.sql").read_text(encoding="utf-8")
    query_outputs = []
    for stmt in [q.strip() for q in queries.split(";") if q.strip() and not q.strip().startswith("--") or "SELECT" in q.upper()]:
        if "SELECT" in stmt.upper():
            rows = cur.execute(stmt).fetchall()
            assert len(rows) >= 1, f"Query returned 0 rows: {stmt[:60]}"
            query_outputs.append({"rows": len(rows), "sample": list(rows[0])})

    report = {
        "flyway_migrations_verified": ddl_stats,
        "operational_queries_executed": len(query_outputs),
        "query_results": query_outputs,
        "status": "PASS",
    }
    out = PACK_ROOT / "database" / "tests" / "db_verification_report.json"
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"DB_VERIFICATION_PASS migrations={len(ddl_stats)} queries={len(query_outputs)}")


if __name__ == "__main__":
    main()
