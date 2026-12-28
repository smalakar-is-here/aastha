"""End-to-end analysis: campaign -> extracted fields -> consistency + reuse + linking -> risk."""
from __future__ import annotations

import os

from . import __version__
from .case_linking.matcher import load_default as load_matcher
from .case_linking.registry import CaseRecord, CaseRegistry, pair_features
from .common.schemas import AnalysisResult, CampaignIn, DocumentResult, Signal
from .common.text import mask_contacts
from .document_ai import handwriting as _hw
from .document_ai import ocr
from .document_ai.extract import extract_fields, match_diagnosis, match_hospital
from .nlp import ner as _ner
from .risk.scorer import consistency_signals, linking_signals, score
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


class Analyzer:
    """engine: "evaluated" (default), the models tested in paper version 8 (risk/evaluated.py), or "standard", those of release 0.2.
    Without an argument the environment variable AASTHA_ENGINE decides. use_matcher=False (rules only) means "standard"."""

    def __init__(self, registry: CaseRegistry | None = None, use_matcher: bool = True, engine: str | None = None) -> None:
        self.registry = registry or CaseRegistry(matcher=_MATCHER if use_matcher else None)
        self.engine_name = engine or (os.environ.get("AASTHA_ENGINE") or "evaluated" if use_matcher else "standard")
        if self.engine_name not in ("standard", "evaluated"):
            raise ValueError(f"unknown engine {self.engine_name!r}: use 'standard' or 'evaluated'")
        self.engine = None
        if self.engine_name == "evaluated":  # a missing model file is an error here, never a silent change of the engine
            from .risk.evaluated import EvaluatedEngine

            self.engine = EvaluatedEngine()
        self.versions = MODEL_VERSIONS | (self.engine.versions if self.engine else {})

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
            text, conf, h = d.text, None, None
            if d.image_b64:
                try:
                    img = decode_image(d.image_b64)
                    h = phash(img)
                    hashes.append(h)
                    if not text:
                        text, conf = ocr.ocr_image(img)
                except (UnreadableImage, RuntimeError):
                    if not text:
                        signals.append(Signal(code="DOC_UNREADABLE", severity=0.2,
                                              message_en=f"Document {d.doc_id} could not be read automatically.",
                                              message_bn=f"নথি {d.doc_id} স্বয়ংক্রিয়ভাবে পড়া যায়নি।"))
            docs.append(DocumentResult(doc_id=d.doc_id, doc_type=d.doc_type,
                                       fields=extract_fields(text or ""), phash=h, ocr_confidence=conf))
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

    def analyze(self, c: CampaignIn, register: bool = True) -> AnalysisResult:
        rec, docs, signals = self.build_record(c)
        claim = rec.fields
        if self.engine:
            from .risk.evaluated import evidence

            ids = sorted(self.registry.candidates(rec))
            matches, probs = self.engine.match(ids, [pair_features(rec, self.registry.cases[i]) for i in ids])
            x = self.engine.inputs(signals, *evidence(claim, docs), probs, matches)
            signals += linking_signals(matches)
            risk = self.engine.score(x)
            level, risk = self.engine.route(risk, c.text), round(risk, 3)
        else:
            matches = self.registry.find_matches(rec)
            signals += linking_signals(matches)
            risk, level = score(signals)
        if register:
            self.registry.add(rec, matches)

        return AnalysisResult(campaign_id=c.campaign_id, risk_level=level, risk_score=risk,
                              claim_fields=claim, documents=docs,
                              signals=sorted(signals, key=lambda s: -s.severity),
                              case_matches=matches, model_versions=self.versions)
