"""Keeps the known campaigns in a database: a restart forgets nothing, and several instances of the service know the same.

AASTHA_DATABASE_URL   postgresql://user:password@host:5432/name   or   sqlite:////data/cases.db   (empty: memory only)

aastha_ml_cases  one JSON record for each campaign: the names, hospital, amount and illness that were read, the appeal text
                 with masked contacts, payment numbers only as keyed HMAC. Files are not stored, only their fingerprints.
                 An erased campaign leaves its ID with an empty record, so that the other instances forget it, too.
aastha_ml_audit  who analyzed or erased which campaign, when, and with which result
aastha_ml_desk_* jobs, results and decisions of the verifiers: see desk.py
"""
from __future__ import annotations

import json
import logging
import sqlite3
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict
from datetime import UTC, datetime

from ..common.ids import hmac_id
from ..common.schemas import CaseMatch, ExtractedFields
from .desk import DESK_TABLES, Desk
from .registry import CaseRecord

log = logging.getLogger(__name__)
MEMORY = "sqlite:///:memory:"
_LOCK = 7_205_001  # any fixed number: the PostgreSQL lock that all instances share
_TABLES = (
    "CREATE TABLE IF NOT EXISTS aastha_ml_cases (campaign_id TEXT PRIMARY KEY, record TEXT NOT NULL, rev BIGINT NOT NULL DEFAULT 0)",
    "CREATE TABLE IF NOT EXISTS aastha_ml_meta (name TEXT PRIMARY KEY, value TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS aastha_ml_audit (at TEXT NOT NULL, caller TEXT NOT NULL, action TEXT NOT NULL, campaign_id TEXT NOT NULL, result TEXT NOT NULL)",
    "CREATE INDEX IF NOT EXISTS aastha_ml_cases_rev ON aastha_ml_cases (rev)",
    "CREATE INDEX IF NOT EXISTS aastha_ml_audit_id ON aastha_ml_audit (campaign_id)",
)


class StorageError(RuntimeError):
    """The database cannot be used."""


def _dump(rec: CaseRecord, matches: list[CaseMatch]) -> str:
    d = asdict(rec) | {"fields": rec.fields.model_dump(), "doc_fields": [f.model_dump() for f in rec.doc_fields]}
    return json.dumps({"case": d, "matches": [m.model_dump() for m in matches]}, ensure_ascii=False)


def _load(text: str) -> tuple[CaseRecord, list[CaseMatch]]:
    d = json.loads(text)
    c = d["case"]
    c["fields"], c["doc_fields"] = ExtractedFields(**c["fields"]), [ExtractedFields(**f) for f in c["doc_fields"]]
    return CaseRecord(**c), [CaseMatch(**m) for m in d["matches"]]


class CaseStore(Desk):
    """Use every method except ok() inside `with store.exclusive():`, one transaction that only one instance can have at a time."""

    def __init__(self, url: str, wait_seconds: float = 30) -> None:
        self.kind = "sqlite" if url.startswith("sqlite:///") else "postgresql"
        if self.kind == "postgresql" and not url.startswith(("postgresql://", "postgres://")):
            raise StorageError("AASTHA_DATABASE_URL must start with postgresql:// or sqlite:/// (not jdbc:)")
        self._url, self._lock, self._conn = url, threading.RLock(), None
        end = time.monotonic() + wait_seconds  # the database may start later than the service
        while True:
            try:
                with self.exclusive():
                    self._create()
                break
            except StorageError:
                if time.monotonic() > end:
                    raise
                time.sleep(1)
        with self.exclusive():
            self._check_key()

    # ---------- connection ----------
    def _connect(self):
        if self.kind == "sqlite":
            return sqlite3.connect(self._url.removeprefix("sqlite:///"), timeout=30, check_same_thread=False, isolation_level=None)
        import psycopg

        return psycopg.connect(self._url, autocommit=True, connect_timeout=5,
                               options="-c lock_timeout=30s -c statement_timeout=60s -c idle_in_transaction_session_timeout=60s")

    def _errors(self) -> tuple:
        if self.kind == "sqlite":
            return (sqlite3.Error,)
        import psycopg

        return (psycopg.Error,)

    def _close(self) -> None:
        conn, self._conn = self._conn, None
        if conn is not None:
            try:
                conn.close()
            except self._errors():
                pass

    def _undo(self) -> None:
        """Undo the transaction. The connection is closed, too, unless the data lives in it."""
        if self._url != MEMORY:
            self._close()
        elif self._conn is not None and self._conn.in_transaction:
            self._conn.execute("ROLLBACK")

    def _begin(self) -> None:
        if self._conn is None:
            self._conn = self._connect()
        self._conn.execute("BEGIN IMMEDIATE" if self.kind == "sqlite" else "BEGIN")
        if self.kind == "postgresql":
            self._conn.execute("SELECT pg_advisory_xact_lock(%s)", (_LOCK,))

    @contextmanager
    def exclusive(self) -> Iterator[None]:
        errors = self._errors()
        with self._lock:
            try:
                try:
                    self._begin()
                except errors:  # the connection was lost since the last request: open it again, once
                    self._undo()
                    self._begin()
                yield
                self._conn.execute("COMMIT")
            except errors as e:
                self._undo()
                # the message of the driver can contain the address and the user of the database
                raise StorageError(f"the {self.kind} database cannot be used ({type(e).__name__})") from e
            except BaseException:
                self._undo()
                raise

    def _run(self, sql: str, args: tuple = ()) -> list[tuple]:
        cur = self._conn.execute(sql if self.kind == "sqlite" else sql.replace("?", "%s"), args)
        return cur.fetchall() if cur.description else []

    def _create(self) -> None:
        self._run(_TABLES[0])
        if self.kind == "postgresql":  # a database of version 0.4.0 has no column rev
            self._run("ALTER TABLE aastha_ml_cases ADD COLUMN IF NOT EXISTS rev BIGINT NOT NULL DEFAULT 0")
        elif "rev" not in [c[1] for c in self._run("PRAGMA table_info(aastha_ml_cases)")]:
            self._run("ALTER TABLE aastha_ml_cases ADD COLUMN rev BIGINT NOT NULL DEFAULT 0")
        for sql in _TABLES[1:] + DESK_TABLES:
            self._run(sql)

    def _check_key(self) -> None:
        """Payment numbers are compared as HMAC. With another key no old number would ever match again, without any error."""
        mark = hmac_id("key-check", "check")
        self._run("INSERT INTO aastha_ml_meta VALUES ('hmac_key', ?) ON CONFLICT (name) DO NOTHING", (mark,))
        if self._run("SELECT value FROM aastha_ml_meta WHERE name = 'hmac_key'")[0][0] != mark:
            raise StorageError("AASTHA_HMAC_KEY is not the key this database was filled with. Use the earlier key, or an empty database.")

    # ---------- campaigns ----------
    def changes(self, since: int) -> list[tuple[int, str, tuple[CaseRecord, list[CaseMatch]] | None]]:
        """(revision, campaign_id, record and matches, or None if erased) of everything after revision `since`."""
        rows = self._run("SELECT rev, campaign_id, record FROM aastha_ml_cases WHERE rev > ? ORDER BY rev, campaign_id", (since,))
        return [(rev, cid, _load(text) if text else None) for rev, cid, text in rows]

    def _put(self, campaign_id: str, record: str) -> int:
        rev = self._run("SELECT COALESCE(MAX(rev), 0) + 1 FROM aastha_ml_cases")[0][0]
        self._run("INSERT INTO aastha_ml_cases (campaign_id, record, rev) VALUES (?, ?, ?) "
                  "ON CONFLICT (campaign_id) DO UPDATE SET record = excluded.record, rev = excluded.rev", (campaign_id, record, rev))
        return rev

    def save(self, rec: CaseRecord, matches: list[CaseMatch]) -> int:
        return self._put(rec.campaign_id, _dump(rec, matches))

    def erase(self, campaign_id: str) -> int:
        return self._put(campaign_id, "")

    # ---------- audit ----------
    def note(self, caller: str, action: str, campaign_id: str, result: str) -> None:
        self._run("INSERT INTO aastha_ml_audit VALUES (?, ?, ?, ?, ?)",
                  (datetime.now(UTC).isoformat(timespec="milliseconds"), caller, action, campaign_id, result))

    def audit(self, campaign_id: str | None, limit: int) -> list[dict]:
        where, args = ("WHERE campaign_id = ?", (campaign_id, limit)) if campaign_id else ("", (limit,))
        rows = self._run(f"SELECT at, caller, action, campaign_id, result FROM aastha_ml_audit {where} ORDER BY at DESC LIMIT ?", args)
        return [dict(zip(("at", "caller", "action", "campaign_id", "result"), r)) for r in rows]

    def ok(self) -> bool:
        try:
            with self.exclusive():
                return True
        except StorageError:
            return False


def open_store(url: str | None) -> CaseStore | None:
    if not url:
        log.warning("AASTHA_DATABASE_URL is not set: campaigns are kept in memory and forgotten at a restart.")
        return None
    return CaseStore(url)
