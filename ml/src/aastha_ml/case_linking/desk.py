"""The part of the database about work and quality: jobs that wait, results, and what the verifiers decided.

aastha_ml_desk_jobs       campaigns that wait for their analysis. The campaign and the answer are encrypted; the campaign is deleted
                          when the job ends, the answer after AASTHA_JOB_KEEP_DAYS (default 7)
aastha_ml_desk_results    the last result of each known campaign: level, score, signal codes, inputs of the scorer. No names, no text
aastha_ml_desk_events     one row for each analysis, without campaign ID: for the alarms in quality.py
aastha_ml_desk_decisions  what the verifier found out, with the result of that time. Deleted with the campaign
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import uuid
from datetime import UTC, datetime, timedelta

from cryptography.fernet import Fernet, InvalidToken

from ..common.ids import secret

LEASE_SECONDS = 180   # a job whose worker gave no sign of life for so long is given to another one
MAX_ATTEMPTS = 3
_RESULT = "at, risk_level, risk_score, script, codes, inputs, versions"
DESK_TABLES = (
    ("CREATE TABLE IF NOT EXISTS aastha_ml_desk_jobs (job_id TEXT PRIMARY KEY, campaign_id TEXT NOT NULL, state TEXT NOT NULL, caller TEXT NOT NULL, "
     "size BIGINT NOT NULL, worker TEXT NOT NULL DEFAULT '', attempts INTEGER NOT NULL DEFAULT 0, created TEXT NOT NULL, changed TEXT NOT NULL, "
     "campaign TEXT NOT NULL, answer TEXT NOT NULL DEFAULT '', error TEXT NOT NULL DEFAULT '')"),
    "CREATE INDEX IF NOT EXISTS aastha_ml_desk_jobs_state ON aastha_ml_desk_jobs (state, created)",
    "CREATE INDEX IF NOT EXISTS aastha_ml_desk_jobs_campaign ON aastha_ml_desk_jobs (campaign_id)",
    ("CREATE TABLE IF NOT EXISTS aastha_ml_desk_results (campaign_id TEXT PRIMARY KEY, at TEXT NOT NULL, risk_level TEXT NOT NULL, "
     "risk_score DOUBLE PRECISION NOT NULL, script TEXT NOT NULL, codes TEXT NOT NULL, inputs TEXT NOT NULL, versions TEXT NOT NULL)"),
    "CREATE TABLE IF NOT EXISTS aastha_ml_desk_events (at TEXT NOT NULL, risk_level TEXT NOT NULL, script TEXT NOT NULL, codes TEXT NOT NULL)",
    "CREATE INDEX IF NOT EXISTS aastha_ml_desk_events_at ON aastha_ml_desk_events (at)",
    ("CREATE TABLE IF NOT EXISTS aastha_ml_desk_decisions (campaign_id TEXT PRIMARY KEY, decided TEXT NOT NULL, caller TEXT NOT NULL, outcome TEXT NOT NULL, "
     "wrong_codes TEXT NOT NULL, at TEXT NOT NULL, risk_level TEXT NOT NULL, risk_score DOUBLE PRECISION NOT NULL, script TEXT NOT NULL, codes TEXT NOT NULL, "
     "inputs TEXT NOT NULL, versions TEXT NOT NULL)"),
)


class JobGone(RuntimeError):
    """The campaign was erased, or another worker took the job over: the result must not be saved."""


def now(**ago: float) -> str:
    return (datetime.now(UTC) - timedelta(**ago)).isoformat(timespec="microseconds")


def _cipher() -> Fernet:
    """The key comes from AASTHA_HMAC_KEY. Another purpose in the hash gives another key than the one for payment numbers."""
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(b"aastha jobs:" + secret()).digest()))


def _seal(text: str) -> str:
    return _cipher().encrypt(text.encode()).decode()


def _open(text: str) -> str:
    return _cipher().decrypt(text.encode()).decode()


class Desk:
    """Part of CaseStore. Like there: use every method inside `with store.exclusive():`."""

    # ---------- jobs ----------
    def submit(self, campaign_id: str, campaign: str, caller: str) -> dict:
        """Put a campaign (JSON) into the queue. A version of it that still waits is replaced."""
        self._run("UPDATE aastha_ml_desk_jobs SET state = 'replaced', campaign = '', size = 0, changed = ? WHERE campaign_id = ? AND state = 'queued'", (now(), campaign_id))
        job, sealed = uuid.uuid4().hex, _seal(campaign)
        self._run("INSERT INTO aastha_ml_desk_jobs (job_id, campaign_id, state, caller, created, changed, campaign, size) VALUES (?, ?, 'queued', ?, ?, ?, ?, ?)",
                  (job, campaign_id, caller, now(), now(), sealed, len(sealed)))
        return self.jobs([job])[0]

    def waiting(self) -> tuple[int, float, float]:
        """How many jobs wait or run, for how many seconds the oldest waiting one has been waiting, and the size of all in MB."""
        n, oldest, size = self._run("SELECT COUNT(*), MIN(CASE WHEN state = 'queued' THEN created END), COALESCE(SUM(size), 0) FROM aastha_ml_desk_jobs WHERE state IN ('queued', 'running')")[0]
        return n, (datetime.now(UTC) - datetime.fromisoformat(oldest)).total_seconds() if oldest else 0.0, float(size) / 1e6

    def jobs(self, ids: list[str]) -> list[dict]:
        """The jobs that are known, in the order of `ids`."""
        rows = self._run("SELECT job_id, campaign_id, state, attempts, created, changed, answer, error FROM aastha_ml_desk_jobs "
                         f"WHERE job_id IN ({', '.join('?' * len(ids))})", tuple(ids))
        found = {r[0]: {"job_id": r[0], "campaign_id": r[1], "state": r[2], "attempts": r[3], "created": r[4], "changed": r[5],
                        "result": json.loads(_open(r[6])) if r[6] else None, "error": r[7] or None} for r in rows}
        return [found[i] for i in dict.fromkeys(ids) if i in found]

    def claim(self, worker: str) -> tuple[str, str, str] | None:
        """(job_id, campaign as JSON, caller) of the oldest waiting job. Also tidies up: lost workers, old answers."""
        old = now(seconds=LEASE_SECONDS)
        self._run("UPDATE aastha_ml_desk_jobs SET state = 'failed', campaign = '', changed = ?, error = 'the service stopped while working on it' "
                  "WHERE state = 'running' AND changed < ? AND attempts >= ?", (now(), old, MAX_ATTEMPTS))
        self._run("UPDATE aastha_ml_desk_jobs SET state = 'queued', worker = '' WHERE state = 'running' AND changed < ?", (old,))
        self._run("DELETE FROM aastha_ml_desk_jobs WHERE state IN ('done', 'failed', 'replaced') AND changed < ?",
                  (now(days=float(os.environ.get("AASTHA_JOB_KEEP_DAYS", "7"))),))
        # two versions of one campaign are never analyzed at the same time, so the last one sent also comes last
        rows = self._run("SELECT job_id, campaign, caller FROM aastha_ml_desk_jobs q WHERE state = 'queued' AND NOT EXISTS (SELECT 1 FROM aastha_ml_desk_jobs r "
                         "WHERE r.campaign_id = q.campaign_id AND r.state = 'running') ORDER BY created, job_id LIMIT 1")
        if not rows:
            return None
        job, campaign, caller = rows[0]
        self._run("UPDATE aastha_ml_desk_jobs SET state = 'running', worker = ?, attempts = attempts + 1, changed = ? WHERE job_id = ?", (worker, now(), job))
        try:
            return job, _open(campaign), caller
        except InvalidToken:  # cannot happen while the key fits the database (store.py checks it)
            self._run("UPDATE aastha_ml_desk_jobs SET state = 'failed', campaign = '', error = 'the campaign cannot be decrypted' WHERE job_id = ?", (job,))
            return None

    def alive(self, worker: str, jobs: list[str]) -> None:
        for job in jobs:
            self._run("UPDATE aastha_ml_desk_jobs SET changed = ? WHERE job_id = ? AND worker = ? AND state = 'running'", (now(), job, worker))

    def finish(self, job: str, worker: str, answer: str) -> None:
        """In the same transaction as the result, so that a job is never done twice and never half."""
        if not self._run("SELECT 1 FROM aastha_ml_desk_jobs WHERE job_id = ? AND worker = ? AND state = 'running'", (job, worker)):
            raise JobGone(job)
        self._run("UPDATE aastha_ml_desk_jobs SET state = 'done', campaign = '', answer = ?, changed = ? WHERE job_id = ?", (_seal(answer), now(), job))

    def fail(self, job: str, worker: str, error: str) -> None:
        """Back into the queue, or given up after three attempts."""
        mine, args = "WHERE job_id = ? AND worker = ? AND state = 'running'", (job, worker)
        self._run(f"UPDATE aastha_ml_desk_jobs SET state = 'failed', campaign = '', changed = ?, error = ? {mine} AND attempts >= ?", (now(), error, *args, MAX_ATTEMPTS))
        self._run(f"UPDATE aastha_ml_desk_jobs SET state = 'queued', worker = '', changed = ? {mine}", (now(), *args))

    def release(self, worker: str) -> None:
        """This instance stops: another one, or the next start, does its jobs again."""
        self._run("UPDATE aastha_ml_desk_jobs SET state = 'queued', worker = '', attempts = attempts - 1 WHERE worker = ? AND state = 'running'", (worker,))

    def failed_since(self, since: str) -> int:
        return self._run("SELECT COUNT(*) FROM aastha_ml_desk_jobs WHERE state = 'failed' AND changed >= ?", (since,))[0][0]

    # ---------- results and decisions ----------
    def remember(self, campaign_id: str | None, level: str, score: float, script: str, codes: list[str], inputs: dict, versions: dict) -> None:
        """campaign_id None: only counted (a post from elsewhere, which is not kept)."""
        at, codes_text = now(), json.dumps(sorted(set(codes)))
        self._run("DELETE FROM aastha_ml_desk_events WHERE at < ?", (now(days=90),))
        self._run("INSERT INTO aastha_ml_desk_events (at, risk_level, script, codes) VALUES (?, ?, ?, ?)", (at, level, script, codes_text))
        if campaign_id is not None:
            self._run(f"INSERT INTO aastha_ml_desk_results (campaign_id, {_RESULT}) VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT (campaign_id) DO UPDATE SET "
                      + ", ".join(f"{c} = excluded.{c}" for c in _RESULT.split(", ")),
                      (campaign_id, at, level, score, script, codes_text, json.dumps(inputs), json.dumps(versions)))

    def decide(self, campaign_id: str, outcome: str, wrong: list[str], caller: str) -> bool:
        """False: this campaign was never analyzed. A second decision replaces the first."""
        rows = self._run(f"SELECT {_RESULT} FROM aastha_ml_desk_results WHERE campaign_id = ?", (campaign_id,))
        if not rows:
            return False
        names = "campaign_id, decided, caller, outcome, wrong_codes, " + _RESULT
        self._run(f"INSERT INTO aastha_ml_desk_decisions ({names}) VALUES ({', '.join('?' * 12)}) ON CONFLICT (campaign_id) DO UPDATE SET "
                  + ", ".join(f"{c} = excluded.{c}" for c in names.split(", ")[1:]),
                  (campaign_id, now(), caller, outcome, json.dumps(sorted(set(wrong))), *rows[0]))
        return True

    def decisions(self, since: str) -> list[dict]:
        """Without campaign IDs: good enough to measure the quality and to train on."""
        rows = self._run(f"SELECT decided, outcome, wrong_codes, {_RESULT} FROM aastha_ml_desk_decisions WHERE decided >= ? ORDER BY decided", (since,))
        names = ["decided", "outcome", "wrong_codes", "analyzed", "risk_level", "risk_score", "script", "codes", "inputs", "versions"]
        return [{n: json.loads(v) if n in ("wrong_codes", "codes", "inputs", "versions") else v for n, v in zip(names, r)} for r in rows]

    def events(self, since: str) -> list[tuple[str, str, list[str]]]:
        """(time, risk level, signal codes) of every analysis."""
        return [(at, level, json.loads(codes)) for at, level, codes in self._run("SELECT at, risk_level, codes FROM aastha_ml_desk_events WHERE at >= ?", (since,))]

    def forget(self, campaign_id: str) -> bool:
        """Everything here about one campaign. True if there was anything."""
        found = False
        for table in ("jobs", "results", "decisions"):
            found |= bool(self._run(f"SELECT 1 FROM aastha_ml_desk_{table} WHERE campaign_id = ? LIMIT 1", (campaign_id,)))
            self._run(f"DELETE FROM aastha_ml_desk_{table} WHERE campaign_id = ?", (campaign_id,))
        return found
