"""End-to-end analysis: campaign -> extracted fields -> consistency + reuse + linking -> risk."""
from __future__ import annotations

import os
import threading
from collections.abc import Iterator
from contextlib import contextmanager

from . import __version__
from .case_linking.matcher import load_default as load_matcher
from .case_linking.registry import CaseRecord, CaseRegistry, pair_features
from .case_linking.store import MEMORY, CaseStore
from .common.schemas import (
    AnalysisResult,
    CampaignIn,
    DocumentIn,
    DocumentResult,
    RiskLevel,
    Signal,
)
from .common.text import mask_contacts
from .document_ai import handwriting as _hw
from .document_ai import ocr
from .document_ai.extract import extract_fields, match_diagnosis, match_hospital
from .document_ai.pages import FileContent, read_file
from .nlp import ner as _ner
from .risk.evaluated import INPUTS, script_of
from .risk.scorer import (
    consistency_signals,
    copied_appeal,
    linking_signals,
    nothing_to_check,
    score,
)
from .vision.reuse import UnreadableImage, decode_image, phash

_MATCHER = load_matcher()
MODEL_VERSIONS = {
    "pipeline": __version__,
    "extractor": "rules+gazetteer-v1",
    "ocr": ocr.BACKEND,
    "reuse": "phash256-v1",
    "matcher": _MATCHER.version if _MATCHER else "rules-v0+snr0994",
    "risk": "monce_tri_v3",
    "ner": _ner.VERSION if _ner.available() else "off",
    "handwriting": _hw.VERSION if any(_hw.available().values()) else "cw_alg_v3",
}


def document_result(d: DocumentIn, file: FileContent | None) -> DocumentResult:
    text = file.text if file else d.text
    return DocumentResult(doc_id=d.doc_id, doc_type=d.doc_type, fields=extract_fields(text or ""),
                          phash=file.hashes[0] if file and file.hashes else None, ocr_confidence=file.confidence if file else None,
                          pages=file.pages if file else None, pages_read=file.pages_read if file else None)


class Analyzer:
    """engine: "evaluated" (default), the models tested in paper version 8 (risk/evaluated.py), or "standard", those of release 0.2.
    Without an argument the environment variable AASTHA_ENGINE decides. use_matcher=False (rules only) means "standard".
    store: the database of the known campaigns. Without it they are only kept in memory.
    desk: jobs, results and decisions, in the same database or also in memory."""

    def __init__(self, registry: CaseRegistry | None = None, use_matcher: bool = True, engine: str | None = None,
                 store: CaseStore | None = None) -> None:
        self.registry = registry or CaseRegistry(matcher=_MATCHER if use_matcher else None)
        self.engine_name = engine or (os.environ.get("AASTHA_ENGINE") or "evaluated" if use_matcher else "standard")
        if self.engine_name not in ("standard", "evaluated"):
            raise ValueError(f"unknown engine {self.engine_name!r}: use 'standard' or 'evaluated'")
        self.engine = None
        if self.engine_name == "evaluated":  # a missing model file is an error here, never a silent change of the engine
            from .risk.evaluated import EvaluatedEngine

            self.engine = EvaluatedEngine()
        self.versions = MODEL_VERSIONS | (self.engine.versions if self.engine else {})
        # the lock protects the registry: requests run in several threads. rev: the last change of the database that it contains
        self.store, self.lock, self.rev = store, threading.RLock(), -1
        self.desk = store or CaseStore(MEMORY)
        with self._database():
            pass

    def build_record(self, c: CampaignIn) -> tuple[CaseRecord, list[DocumentResult], list[Signal]]:
        """Extract everything about one campaign (no linking): record + per-document results + signals."""
        signals: list[Signal] = []
        claim = extract_fields(c.text, c.payment_number)
        form = {"patient_name": (c.patient_name or "").strip() or None, "amount_bdt": c.amount_bdt,
                "hospital": (match_hospital(c.hospital) or c.hospital.strip() or None) if c.hospital else None,
                "diagnosis": match_diagnosis(c.diagnosis) if c.diagnosis else None}
        claim = claim.model_copy(update={k: v for k, v in form.items() if v is not None})

        docs: list[DocumentResult] = []
        hashes: list[str] = []
        for d in c.documents:
            file = None
            if d.image_b64:
                try:
                    file = read_file(d.image_b64, d.text)
                    hashes += file.hashes
                except UnreadableImage:
                    pass
                if not d.text and (file is None or file.ocr_error):
                    signals.append(Signal(code="DOC_UNREADABLE", severity=0.2,
                                          message_en=f"Document {d.doc_id} could not be read automatically.",
                                          message_bn=f"নথি {d.doc_id} স্বয়ংক্রিয়ভাবে পড়া যায়নি।"))
                elif file and file.pages_read < file.pages:
                    signals.append(Signal(code="DOC_PARTLY_READ", severity=0.1,
                                          message_en=f"Only the first {file.pages_read} of {file.pages} pages of document {d.doc_id} were checked.",
                                          message_bn=f"নথি {d.doc_id}-এর {file.pages} পৃষ্ঠার মধ্যে শুধু প্রথম {file.pages_read} পৃষ্ঠা যাচাই করা হয়েছে।"))
                if file and file.editor:
                    signals.append(Signal(code="DOC_EDITED", severity=0.3,
                                          message_en=f"Document {d.doc_id} was saved with {file.editor}. That is no proof of a forgery: compare it with the original.",
                                          message_bn=f"নথি {d.doc_id} {file.editor} দিয়ে সংরক্ষণ করা হয়েছে। এটি জালিয়াতির প্রমাণ নয়: মূল নথির সাথে মিলিয়ে দেখুন।"))
            docs.append(document_result(d, file))
        for i, b in enumerate(c.images, 1):
            try:
                hashes.append(phash(decode_image(b)))
            except UnreadableImage:
                signals.append(Signal(code="PHOTO_UNREADABLE", severity=0.1,
                                      message_en=f"Photo {i} could not be opened, so its reuse was not checked.",
                                      message_bn=f"ছবি {i} খোলা যায়নি, তাই পুনর্ব্যবহার যাচাই করা হয়নি।"))

        signals += consistency_signals(claim, docs)
        rec = CaseRecord(campaign_id=c.campaign_id, source=c.source, text=mask_contacts(c.text), fields=claim,
                         doc_hashes=hashes, doc_fields=[d.fields for d in docs])
        return rec, docs, signals

    @contextmanager
    def _database(self) -> Iterator[None]:
        """The registry with all changes of the other instances. No other instance can change anything until the block ends."""
        with self.lock:
            if not self.store:
                with self.desk.exclusive():
                    yield
                return
            with self.store.exclusive():
                changes = self.store.changes(self.rev)
                for rev, cid, case in changes:
                    self.registry.remove(cid)
                    if case:
                        self.registry.add(case[0], [])
                    self.rev = max(self.rev, rev)
                for _, cid, case in changes:
                    if case:
                        self.registry.link(cid, case[1])
                yield

    def analyze(self, c: CampaignIn, register: bool = True, caller: str = "", job: tuple[str, str] | None = None) -> AnalysisResult:
        """job: (job, worker) if it waited in the queue. It is done in the same moment as the result is saved."""
        rec, docs, signals = self.build_record(c)  # slow (OCR), so outside the lock
        with self.lock:
            with self._database():
                result, inputs = self._judge(c, rec, docs, signals)
                self.desk.remember(rec.campaign_id if register else None, result.risk_level.value, result.risk_score, script_of(c.text),
                                   [s.code for s in result.signals], inputs, self.versions)
                if job:
                    self.desk.finish(*job, result.model_dump_json())
                if register and self.store:
                    rev = self.store.save(rec, result.case_matches)
                    self.store.note(caller, "analyze", rec.campaign_id, f"{result.risk_level.value} {result.risk_score}")
            if register:  # only after the database has confirmed: if it fails, the caller gets an error and can send it again
                self.registry.add(rec, result.case_matches)
                self.rev = rev if self.store else self.rev
        return result

    def erase(self, campaign_id: str, caller: str = "") -> bool:
        """Forget one campaign, in the database and in memory."""
        with self.lock:
            with self._database():
                known, waiting = campaign_id in self.registry.cases, self.desk.forget(campaign_id)
                if not known and not waiting:  # waiting: it was still in the queue
                    return False
                if self.store:
                    rev = self.store.erase(campaign_id)
                    self.store.note(caller, "erase", campaign_id, "erased")
            self.registry.remove(campaign_id)
            self.rev = rev if self.store else self.rev
        return True

    def graph(self, campaign_id: str, radius: int) -> dict | None:
        with self._database():
            return self.registry.subgraph(campaign_id, radius) if campaign_id in self.registry.cases else None

    def _judge(self, c: CampaignIn, rec: CaseRecord, docs: list[DocumentResult], signals: list[Signal]) -> tuple[AnalysisResult, dict]:
        """The answer, and the inputs of the scorer (empty for the standard engine): numbers to learn from later."""
        claim, inputs = rec.fields, {}
        if self.engine:
            from .risk.evaluated import evidence

            ids = sorted(self.registry.candidates(rec))
            matches, probs = self.engine.match(ids, [pair_features(rec, self.registry.cases[i]) for i in ids])
            x = self.engine.inputs(signals, *evidence(claim, docs), probs, matches)
            signals += linking_signals(matches)
            inputs, risk = {k: round(float(v), 4) for k, v in zip(INPUTS, x)}, self.engine.score(x)
            level, risk = self.engine.route(risk, c.text), round(risk, 3)
        else:
            matches = self.registry.find_matches(rec)
            signals += linking_signals(matches)
            risk, level = score(signals)
        # Fixed rules beside the models. The score stays, but such a campaign is never "low concern": a person must look at it.
        look = nothing_to_check(docs) or any(s.code == "DOC_EDITED" for s in signals)
        if docs and nothing_to_check(docs):
            signals.append(Signal(code="NOTHING_FOUND_IN_DOCS", severity=0.5,
                                  message_en="No name, hospital, amount or illness was found in the documents, so the claim was not checked.",
                                  message_bn="নথিতে নাম, হাসপাতাল, টাকার পরিমাণ বা রোগ পাওয়া যায়নি, তাই দাবি যাচাই করা হয়নি।"))
        if copies := self.registry.copies(rec):
            numbers = rec.fields.phone_hmac and self.registry.cases[copies[0]].fields.phone_hmac
            signal, new = copied_appeal(copies, matches, bool(numbers))
            signals.append(signal)
            matches, look = sorted(matches + new, key=lambda m: -m.score), True
        if look and level == RiskLevel.low:
            level = RiskLevel.review

        return AnalysisResult(campaign_id=c.campaign_id, risk_level=level, risk_score=risk,
                              claim_fields=claim, documents=docs,
                              signals=sorted(signals, key=lambda s: -s.severity),
                              case_matches=matches, model_versions=self.versions), inputs
