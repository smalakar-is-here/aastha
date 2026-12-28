"""Analyzes waiting campaigns in the background (POST /v1/jobs).

AASTHA_WORKERS   how many at the same time in this instance, default 1; 0 = this instance only accepts requests
"""
from __future__ import annotations

import logging
import threading
import uuid

from ..case_linking.desk import LEASE_SECONDS, JobGone
from ..case_linking.store import StorageError
from ..common.schemas import AnalysisResult, CampaignIn
from .observe import ANALYSES

log = logging.getLogger(__name__)


class Workers:
    def __init__(self, analyzer, count: int, idle_seconds: float = 1.0) -> None:
        self.analyzer, self.desk, self.idle, self.name = analyzer, analyzer.desk, idle_seconds, uuid.uuid4().hex
        self.busy: set[str] = set()  # jobs that a thread is really working on
        self.stopped, self.news = threading.Event(), threading.Semaphore(0)
        self.threads = [threading.Thread(target=self._work, name=f"analysis-{i}", daemon=True) for i in range(count)]
        if count:
            self.threads.append(threading.Thread(target=self._sign_of_life, name="analysis-alive", daemon=True))

    def start(self) -> None:
        for t in self.threads:
            t.start()

    def wake(self) -> None:
        """A new job was accepted here: do not wait for the next look into the database."""
        self.news.release()

    def stop(self) -> None:
        self.stopped.set()
        for _ in self.threads:
            self.news.release()
        try:
            with self.desk.exclusive():
                self.desk.release(self.name)
        except StorageError:  # the lease ends by itself
            log.warning("the unfinished jobs could not be given back; another instance takes them in %d s", LEASE_SECONDS)

    def _sign_of_life(self) -> None:
        while not self.stopped.wait(LEASE_SECONDS / 6):
            try:
                with self.desk.exclusive():
                    self.desk.alive(self.name, list(self.busy))
            except StorageError as e:
                log.warning("no sign of life: %s", e)

    def _work(self) -> None:
        while not self.stopped.is_set():
            try:
                again = self.step()
            except StorageError as e:
                log.warning("waiting for the database: %s", e)
                again = False
            if not again:
                self.news.acquire(timeout=self.idle)

    def step(self) -> bool:
        """Do one job. False: there was none."""
        with self.desk.exclusive():
            job = None if self.stopped.is_set() else self.desk.claim(self.name)
        if job is None:
            return False
        job_id, campaign, caller = job
        self.busy.add(job_id)
        try:
            result: AnalysisResult = self.analyzer.analyze(CampaignIn.model_validate_json(campaign), caller=caller, job=(job_id, self.name))
            ANALYSES.labels(result.risk_level.value).inc()
        except JobGone:
            log.info("job %s is not needed any more", job_id)
        except StorageError:
            raise  # the lease ends, then it is done again
        except Exception as e:  # noqa: BLE001 - one bad campaign must not stop the others. The text of the error can contain personal data
            log.error("job %s failed: %s", job_id, type(e).__name__)
            with self.desk.exclusive():
                self.desk.fail(job_id, self.name, f"internal error ({type(e).__name__})")
        finally:
            self.busy.discard(job_id)
        return True
