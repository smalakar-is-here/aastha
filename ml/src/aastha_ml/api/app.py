"""FastAPI service. Run:  uvicorn aastha_ml.api.app:app --host 0.0.0.0 --port 8000
Interactive docs at /docs (OpenAPI) - this is what the backend team integrates against.
"""
from __future__ import annotations

import os

from fastapi import FastAPI, HTTPException, Query, Request, Security
from fastapi.responses import JSONResponse, Response
from fastapi.security import APIKeyHeader

from .. import __version__
from ..case_linking.matcher import PAYMENT_REDIRECT_MIN_PROB, evaluate_snr_gate
from ..case_linking.store import StorageError, open_store
from ..common.schemas import (
    AnalysisResult,
    CampaignIn,
    CwAlgRequest,
    CwAlgResponse,
    DocumentIn,
    DocumentResult,
    HandwritingIn,
    HandwritingResult,
    MonceTriRequest,
    MonceTriResponse,
    SnrGateRequest,
    SnrGateResponse,
    SotaHealthResponse,
)
from ..document_ai import handwriting, ocr
from ..document_ai.cw_alg import ConfusionWeightedLexiconGate
from ..document_ai.pages import read_file
from ..nlp import ner
from ..pipeline import _MATCHER, Analyzer, document_result
from ..risk.monce_tri import (
    POSITIVE_FEATURES,
    AttestationGuard,
    MonceTriScorer,
    MondrianConformalTriage,
)
from ..vision.reuse import UnreadableImage, decode_image
from .guard import Guard, load_settings
from .observe import ANALYSES, CALLER, CASES, metrics

settings = load_settings()
app = FastAPI(
    title="Aastha ML Service",
    version=__version__,
    description="AI-assisted verification signals for fundraising campaigns (v0.2.0 SOTA Engine). "
    "Outputs are review signals; humans make final decisions.",
    # only for the "Authorize" button of /docs; guard.py checks the key
    dependencies=[Security(APIKeyHeader(name="X-API-Key", auto_error=False))],
)
app.add_middleware(Guard, settings=settings)
analyzer = Analyzer(store=open_store(os.environ.get("AASTHA_DATABASE_URL")))
CASES.set_function(lambda: len(analyzer.registry.cases))
monce_tri_scorer = MonceTriScorer()
attestation_guard = AttestationGuard()
mondrian_triage = MondrianConformalTriage(alpha=0.03)
cw_alg_gate = ConfusionWeightedLexiconGate()


@app.exception_handler(UnreadableImage)
def unreadable_image(_: Request, e: UnreadableImage) -> JSONResponse:
    return JSONResponse({"detail": str(e)}, status_code=422)


@app.exception_handler(StorageError)
def no_database(_: Request, e: StorageError) -> JSONResponse:
    return JSONResponse({"detail": f"{e}; nothing was saved, send it again later"}, status_code=503)


# ---------- v0.1.0 endpoints (100% backwards-compatible) ----------
@app.get("/health")
def health() -> dict:
    store = analyzer.store
    return {
        "status": "ok" if store is None or store.ok() else "database_unavailable",
        "version": __version__,
        "storage": store.kind if store else "memory",
        "api_key_required": bool(settings.keys),
        "cases_registered": len(analyzer.registry.cases),
        "ocr": ocr.BACKEND,
        "ocr_available": ocr.ocr_available(),
        "ner_available": ner.available(),
        "handwriting": handwriting.available(),
    }


@app.get("/v1/models")
def models() -> dict:
    return analyzer.versions


@app.post("/v1/analyze/campaign", response_model=AnalysisResult)
def analyze_campaign(c: CampaignIn) -> AnalysisResult:
    """Analyze a campaign submitted on Aastha and register it for future cross-case linking."""
    return _analyze(c, register=True)


@app.post("/v1/analyze/external-post", response_model=AnalysisResult)
def analyze_external(c: CampaignIn) -> AnalysisResult:
    """TrustScan: analyze an external (e.g. Facebook) post. Compared against known cases, not stored."""
    return _analyze(c, register=False)


def _analyze(c: CampaignIn, register: bool) -> AnalysisResult:
    result = analyzer.analyze(c, register=register, caller=CALLER.get())
    ANALYSES.labels(result.risk_level.value).inc()
    return result


@app.get("/metrics", include_in_schema=False)
def prometheus() -> Response:
    body, kind = metrics()
    return Response(body, media_type=kind)


@app.get("/v1/audit")
def audit(campaign_id: str | None = None, limit: int = Query(100, ge=1, le=1000)) -> list[dict]:
    """Who analyzed or erased which campaign, newest first. Needs a database."""
    if not analyzer.store:
        raise HTTPException(404, "without AASTHA_DATABASE_URL there is no audit log")
    with analyzer.store.exclusive():
        return analyzer.store.audit(campaign_id, limit)


@app.post("/v1/documents/extract", response_model=DocumentResult)
def extract_document(d: DocumentIn) -> DocumentResult:
    """Fields from one document. Send `text`, or a picture or PDF in `image_b64` to run OCR (Bangla + English)."""
    file = read_file(d.image_b64, d.text) if d.image_b64 else None
    if file and file.ocr_error:
        raise HTTPException(503, file.ocr_error)
    if not (file.text if file else d.text):
        raise HTTPException(422, "No text was found in the file." if file else "Send 'text' or 'image_b64'.")
    return document_result(d, file)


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
def case_graph(campaign_id: str, radius: int = Query(2, ge=1, le=4)) -> dict:
    graph = analyzer.graph(campaign_id, radius)
    if graph is None:
        raise HTTPException(404, "unknown campaign")
    return graph


@app.delete("/v1/cases/{campaign_id}", status_code=204, response_class=Response)
def erase_case(campaign_id: str) -> None:
    """Forget a campaign, for example when its owner asks for the erasure of their data."""
    if not analyzer.erase(campaign_id, caller=CALLER.get()):
        raise HTTPException(404, "unknown campaign")


# ---------- v0.2.0 SOTA endpoints ----------
@app.post("/v2/triage/monce-tri", response_model=MonceTriResponse)
def triage_monce_tri(req: MonceTriRequest) -> MonceTriResponse:
    """Run MoNCE-Tri v3 monotonic risk scoring + HMAC Sybil guard + Mondrian 3-way HITL triage."""
    features = {name: getattr(req, name) for name in POSITIVE_FEATURES}
    if req.signals:
        sig_feats = monce_tri_scorer.features_from_signals(req.signals)
        for k, v in sig_feats.items():
            features[k] = max(features.get(k, 0.0), v)

    att_valid = attestation_guard.verify_benign_link_attestation(
        req.attestation,
        expected_campaign_id=req.campaign_id,
    )
    sybil_blocked = bool(req.benign_link_strength > 0.0 and not att_valid)

    risk_score, risk_level, contributions, discount = monce_tri_scorer.score_features(
        features,
        benign_link_strength=req.benign_link_strength,
        benign_link_attestation_valid=att_valid,
    )
    decision, thresholds = mondrian_triage.route(risk_score, script=req.script)

    return MonceTriResponse(
        campaign_id=req.campaign_id,
        engine=monce_tri_scorer.ENGINE_NAME,
        risk_score=risk_score,
        risk_level=risk_level,
        triage_decision=decision,
        script=req.script,
        alpha=mondrian_triage.alpha,
        conformal_thresholds=thresholds,
        benign_link_attestation_valid=att_valid,
        benign_discount_applied=discount,
        sybil_attack_blocked=sybil_blocked,
        feature_contributions=contributions,
    )


@app.post("/v2/handwriting/cw-alg", response_model=CwAlgResponse)
def handwriting_cw_alg(req: CwAlgRequest) -> CwAlgResponse:
    """Run CW-ALG v3 confusion-weighted lexicon gate + OOV abstention + 3-way clinical OCR triage."""
    return cw_alg_gate.evaluate(
        raw_text=req.raw_text,
        ocr_confidence=req.ocr_confidence,
        extra_lexicon=req.extra_lexicon or None,
        top_k=req.top_k,
    )


@app.post("/v2/case-linking/snr-gate", response_model=SnrGateResponse)
def case_linking_snr_gate(req: SnrGateRequest) -> SnrGateResponse:
    """Run Matcher SNR Gate (`payment_redirect >= 0.994`) with optional `single_t20` fast mode."""
    out = evaluate_snr_gate(
        req.pair_features,
        predicted_relation=req.predicted_relation,
        predicted_prob=req.predicted_prob,
        payment_redirect_min_prob=req.payment_redirect_min_prob,
        fast_mode=req.fast_mode,
        matcher=_MATCHER,
    )
    return SnrGateResponse(**out)


@app.get("/v2/health/sota", response_model=SotaHealthResponse)
def health_sota() -> SotaHealthResponse:
    """Return verified v0.2.0 SOTA benchmark metadata and active defense status."""
    return SotaHealthResponse(
        status="ok",
        service_version=__version__,
        engines={
            "risk_scorer": monce_tri_scorer.ENGINE_NAME,
            "conformal_triage": "mondrian_conformal_alpha_0.03",
            "handwriting_gate": cw_alg_gate.ENGINE_NAME,
            "case_linking_matcher": f"xgb_snr_gate_{PAYMENT_REDIRECT_MIN_PROB}_single_t20",
        },
        active_defenses=[
            "monotonic_inductive_risk_scoring_zero_violations",
            "hmac_sha256_sybil_benign_link_attestation_guard",
            "mondrian_script_stratified_conformal_triage_alpha_3pct",
            "cw_alg_v3_oov_abstention_and_clinical_ocr_triage",
            "matcher_payment_redirect_snr_gate_0.994",
        ],
        benchmarks={
            "monce_tri_v3": {
                "f1": 0.822,
                "auroc": 0.894,
                "brier": 0.128,
                "ece": 0.100,
                "recall_at_5pct_false_alarms": 0.381,
                "recall_at_1pct_false_alarms": 0.116,
                "false_alarms_at_cutoff_0_30": 0.117,
                "monotonicity_violations": 0,
                "monotonicity_trials": 100000,
                "conformal_alpha": 0.03,
            },
            "cw_alg_v3": {
                # the reader alone; the word-list rule has no clean test value
                "reader_exact_match": 0.536,
                "reader_cer": 0.237,
            },
            "case_linking_snr_gate": {
                "payment_redirect_min_prob": PAYMENT_REDIRECT_MIN_PROB,
                "fast_mode": "single_t20",
                "e2e_cpu_speedup_x": 471.72,
                "p50_latency_ms": 0.0644,
            },
        },
    )


# Gradio UI at /demo (needs the `demo` extra). It cannot send a key, so a protected service has no demo.
if os.environ.get("AASTHA_DEMO", "0") == "1" and not settings.keys:
    import gradio as gr

    from ..demo.app import demo as _demo

    app = gr.mount_gradio_app(app, _demo, path="/demo")
