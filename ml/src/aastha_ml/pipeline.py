"""End-to-end analysis: campaign -> extracted fields -> consistency + reuse + linking -> risk."""
from __future__ import annotations

from . import __version__
from .case_linking.matcher import load_default as load_matcher
from .case_linking.registry import CaseRecord, CaseRegistry
from .common.schemas import AnalysisResult, CampaignIn, DocumentResult, Signal
from .document_ai import handwriting as _hw
from .document_ai import ocr
from .document_ai.extract import extract_fields
from .nlp import ner as _ner
from .risk.scorer import consistency_signals, linking_signals, score
from .vision.reuse import decode_image, phash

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
    def __init__(self, registry: CaseRegistry | None = None, use_matcher: bool = True) -> None:
        self.registry = registry or CaseRegistry(matcher=_MATCHER if use_matcher else None)

    def build_record(self, c: CampaignIn) -> tuple[CaseRecord, list[DocumentResult], list[Signal]]:
        """Extract everything about one campaign (no linking): record + per-document results + signals."""
        signals: list[Signal] = []
        claim = extract_fields(c.text, c.payment_number)

        docs: list[DocumentResult] = []
        hashes: list[str] = []
        for d in c.documents:
            text, conf, h = d.text, None, None
            if d.image_b64:
                img = decode_image(d.image_b64)
                h = phash(img)
                hashes.append(h)
                if not text:
                    try:
                        text, conf = ocr.ocr_image(img)
                    except RuntimeError:
                        signals.append(Signal(code="DOC_UNREADABLE", severity=0.2,
                                              message_en=f"Document {d.doc_id} could not be read automatically.",
                                              message_bn=f"নথি {d.doc_id} স্বয়ংক্রিয়ভাবে পড়া যায়নি।"))
            docs.append(DocumentResult(doc_id=d.doc_id, doc_type=d.doc_type,
                                       fields=extract_fields(text or ""), phash=h, ocr_confidence=conf))
        hashes += [phash(decode_image(b)) for b in c.images]

        signals += consistency_signals(claim, docs)
        rec = CaseRecord(campaign_id=c.campaign_id, source=c.source, text=c.text, fields=claim,
                         doc_hashes=hashes, doc_fields=[d.fields for d in docs])
        return rec, docs, signals

    def analyze(self, c: CampaignIn, register: bool = True) -> AnalysisResult:
        rec, docs, signals = self.build_record(c)
        claim = rec.fields
        matches = self.registry.find_matches(rec)
        signals += linking_signals(matches)
        if register:
            self.registry.add(rec, matches)

        risk, level = score(signals)
        return AnalysisResult(campaign_id=c.campaign_id, risk_level=level, risk_score=risk,
                              claim_fields=claim, documents=docs,
                              signals=sorted(signals, key=lambda s: -s.severity),
                              case_matches=matches, model_versions=MODEL_VERSIONS)
