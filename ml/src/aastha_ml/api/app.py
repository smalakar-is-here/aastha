"""FastAPI service. Run:  uvicorn aastha_ml.api.app:app --host 0.0.0.0 --port 8000
Interactive docs at /docs (OpenAPI) - this is what the backend team integrates against.
"""
from __future__ import annotations

import os

from fastapi import FastAPI, HTTPException

from ..common.schemas import (AnalysisResult, CampaignIn, DocumentIn, DocumentResult, HandwritingIn,
                              HandwritingResult)
from ..document_ai import handwriting, ocr
from ..nlp import ner
from ..document_ai.extract import extract_fields
from ..vision.reuse import decode_image, phash
from ..pipeline import MODEL_VERSIONS, Analyzer

app = FastAPI(title="Aastha ML Service", version=MODEL_VERSIONS["pipeline"],
              description="AI-assisted verification signals for fundraising campaigns. "
                          "Outputs are review signals; humans make final decisions.")
analyzer = Analyzer()


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "cases_registered": len(analyzer.registry.cases), "ocr": ocr.BACKEND,
            "ocr_available": ocr.ocr_available(), "ner_available": ner.available(),
            "handwriting": handwriting.available()}


@app.get("/v1/models")
def models() -> dict:
    return MODEL_VERSIONS


@app.post("/v1/analyze/campaign", response_model=AnalysisResult)
def analyze_campaign(c: CampaignIn) -> AnalysisResult:
    """Analyze a campaign submitted on Aastha and register it for future cross-case linking."""
    return analyzer.analyze(c, register=True)


@app.post("/v1/analyze/external-post", response_model=AnalysisResult)
def analyze_external(c: CampaignIn) -> AnalysisResult:
    """TrustScan: analyze an external (e.g. Facebook) post. Compared against known cases, not stored."""
    return analyzer.analyze(c, register=False)


@app.post("/v1/documents/extract", response_model=DocumentResult)
def extract_document(d: DocumentIn) -> DocumentResult:
    """Fields from one document. Send `text`, or `image_b64` to run OCR (Bangla + English)."""
    text, conf, h = d.text, None, None
    if d.image_b64:
        img = decode_image(d.image_b64)
        h = phash(img)
        if not text:
            try:
                text, conf = ocr.ocr_image(img)
            except RuntimeError as e:
                raise HTTPException(503, str(e)) from e
    if not text:
        raise HTTPException(422, "Send 'text' or 'image_b64'.")
    return DocumentResult(doc_id=d.doc_id, doc_type=d.doc_type, fields=extract_fields(text), phash=h,
                          ocr_confidence=conf)


@app.post("/v1/documents/handwriting", response_model=HandwritingResult)
def read_handwriting(d: HandwritingIn) -> HandwritingResult:
    """Read a handwritten prescription: a whole page (word boxes + medicine names) or a single word crop."""
    try:
        out = handwriting.read(decode_image(d.image_b64), d.mode)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    except RuntimeError as e:
        raise HTTPException(503, str(e)) from e
    return HandwritingResult(doc_id=d.doc_id, **out)


@app.get("/v1/cases/{campaign_id}/graph")
def case_graph(campaign_id: str, radius: int = 2) -> dict:
    if campaign_id not in analyzer.registry.cases:
        raise HTTPException(404, "unknown campaign")
    return analyzer.registry.subgraph(campaign_id, radius)


if os.environ.get("AASTHA_DEMO", "0") == "1":  # Gradio UI at /demo (needs the `demo` extra)
    import gradio as gr

    from ..demo.app import demo as _demo

    app = gr.mount_gradio_app(app, _demo, path="/demo")
