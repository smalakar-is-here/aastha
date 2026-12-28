"""Keeps the known campaigns in a database, so that a restart forgets nothing.

AASTHA_DATABASE_URL   postgresql://user:password@host:5432/name   or   sqlite:////data/cases.db   (empty: memory only)

One table with one JSON record for each campaign. It holds the names, hospital, amount and illness that were read, the appeal
text with masked contacts, and payment numbers only as keyed HMAC. Files and pictures are not stored, only their fingerprints.
"""
from __future__ import annotations

import json
import logging
import sqlite3
import threading
import time
from dataclasses import asdict

from ..common.ids import hmac_id
from ..common.schemas import CaseMatch, ExtractedFields
from .registry import CaseRecord

log = logging.getLogger(__name__)
_TABLES = ("CREATE TABLE IF NOT EXISTS aastha_ml_cases (campaign_id TEXT PRIMARY KEY, record TEXT NOT NULL)",
           "CREATE TABLE IF NOT EXISTS aastha_ml_meta (name TEXT PRIMARY KEY, value TEXT NOT NULL)")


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


class CaseStore:
    def __init__(self, url: str, wait_seconds: float = 30) -> None:
        self.kind = "sqlite" if url.startswith("sqlite:///") else "postgresql"
        if self.kind == "postgresql" and not url.startswith(("postgresql://", "postgres://")):
            raise StorageError("AASTHA_DATABASE_URL must start with postgresql:// or sqlite:/// (not jdbc:)")
        self._url, self._lock, self._conn = url, threading.Lock(), None
        end = time.monotonic() + wait_seconds  # the database may start later than the service
        while True:
            try:
                for sql in _TABLES:
                    self._run(sql)
                break
            except StorageError:
                if time.monotonic() > end:
                    raise
                time.sleep(1)
        self._check_key()

    def _connect(self):
        if self.kind == "sqlite":
            return sqlite3.connect(self._url.removeprefix("sqlite:///"), check_same_thread=False, isolation_level=None)
        import psycopg

        return psycopg.connect(self._url, autocommit=True, connect_timeout=5)

    def _run(self, sql: str, args: tuple = (), fetch: bool = False) -> list[tuple]:
        errors: tuple = (sqlite3.Error,)
        if self.kind == "postgresql":
            import psycopg

            errors, sql = (psycopg.Error,), sql.replace("?", "%s")
        with self._lock:
            for attempt in (1, 2):  # every statement can be repeated safely; a closed connection is opened again once
                try:
                    if self._conn is None:
                        self._conn = self._connect()
                    cur = self._conn.execute(sql, args)
                    return cur.fetchall() if fetch else []
                except errors as e:
                    if self._conn is not None:
                        self._conn.close()
                        self._conn = None
                    if attempt == 2:
                        # the message of the driver can contain the address and the user of the database
                        raise StorageError(f"the {self.kind} database cannot be used ({type(e).__name__})") from e
        return []

    def _check_key(self) -> None:
        """Payment numbers are compared as HMAC. With another key no old number would ever match again, without any error."""
        mark = hmac_id("key-check", "check")
        self._run("INSERT INTO aastha_ml_meta VALUES ('hmac_key', ?) ON CONFLICT (name) DO NOTHING", (mark,))
        if self._run("SELECT value FROM aastha_ml_meta WHERE name = 'hmac_key'", fetch=True)[0][0] != mark:
            raise StorageError("AASTHA_HMAC_KEY is not the key this database was filled with. Use the earlier key, or an empty database.")

    def load(self) -> list[tuple[CaseRecord, list[CaseMatch]]]:
        return [_load(r[0]) for r in self._run("SELECT record FROM aastha_ml_cases ORDER BY campaign_id", fetch=True)]

    def save(self, rec: CaseRecord, matches: list[CaseMatch]) -> None:
        self._run("INSERT INTO aastha_ml_cases VALUES (?, ?) ON CONFLICT (campaign_id) DO UPDATE SET record = excluded.record",
                  (rec.campaign_id, _dump(rec, matches)))

    def delete(self, campaign_id: str) -> None:
        self._run("DELETE FROM aastha_ml_cases WHERE campaign_id = ?", (campaign_id,))

    def ok(self) -> bool:
        try:
            self._run("SELECT 1", fetch=True)
            return True
        except StorageError:
            return False


def open_store(url: str | None) -> CaseStore | None:
    if not url:
        log.warning("AASTHA_DATABASE_URL is not set: campaigns are kept in memory and forgotten at a restart.")
        return None
    return CaseStore(url)
