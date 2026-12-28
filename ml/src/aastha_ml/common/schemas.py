"""Request/response schemas for the Aastha ML service (API contracts v1 & v2)."""
from __future__ import annotations

from enum import Enum
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class Category(str, Enum):
    medical = "medical"
    disaster = "disaster"
    personal = "personal"


class DocType(str, Enum):
    cost_estimate = "cost_estimate"
    diagnostic_report = "diagnostic_report"
    invoice = "invoice"
    prescription = "prescription"
    id_document = "id_document"
    other = "other"


class RiskLevel(str, Enum):
    low = "low_concern"
    review = "review_required"
    high = "high_concern"


class TriageDecision(str, Enum):
    AUTO_APPROVE = "AUTO_APPROVE"
    HUMAN_REVIEW = "HUMAN_REVIEW"
    AUTO_FLAG = "AUTO_FLAG"


class ClinicalOcrTriage(str, Enum):
    AUTO_ACCEPT_RX = "AUTO_ACCEPT_RX"
    PHARMACIST_REVIEW = "PHARMACIST_REVIEW"
    REJECT_UNREADABLE = "REJECT_UNREADABLE"


# ---------- v0.1.0 inputs ----------
class DocumentIn(BaseModel):
    doc_id: str = Field(..., max_length=200)
    doc_type: DocType = DocType.other
    text: str | None = Field(None, max_length=100_000, description="Pre-extracted text; if absent, OCR runs on image_b64")
    image_b64: str | None = Field(None, description="Base64 file of the document: PNG, JPG, WebP or PDF")


class CampaignIn(BaseModel):
    campaign_id: str = Field(..., min_length=1, max_length=200)
    category: Category = Category.medical
    source: str = Field("aastha", max_length=100, description="aastha | facebook | other platform name")
    text: str = Field(..., max_length=20_000, description="Appeal text (Bangla / English / Banglish)")
    payment_number: str | None = Field(None, description="bKash/Nagad number; HMAC-ed, never stored raw")
    documents: list[DocumentIn] = Field([], max_length=20)
    images: list[str] = Field([], max_length=20, description="Base64 photos attached to the appeal")
    # What the fundraiser typed into the form. A value given here is used instead of the one read from `text`.
    patient_name: str | None = Field(None, max_length=200, description="Beneficiary name from the campaign form")
    hospital: str | None = Field(None, max_length=300, description="Hospital or institution from the campaign form")
    amount_bdt: float | None = Field(None, gt=0, description="Requested amount (BDT) from the campaign form")
    diagnosis: str | None = Field(None, max_length=300, description="Illness from the campaign form, if it has such a field")


class HandwritingIn(BaseModel):
    doc_id: str
    image_b64: str = Field(..., description="Base64 photo: a whole prescription page or one word crop")
    mode: str = Field("auto", description="auto | page | word | medicine (medicine = crop of one brand name)")


# ---------- v0.1.0 extracted fields ----------
class ExtractedFields(BaseModel):
    patient_name: str | None = None
    hospital: str | None = None
    amount_bdt: float | None = None
    diagnosis: str | None = None
    date: str | None = None
    phone_hmac: str | None = None


class DocumentResult(BaseModel):
    doc_id: str
    doc_type: DocType
    fields: ExtractedFields
    phash: str | None = None
    ocr_confidence: float | None = None
    pages: int | None = Field(None, description="Pages in the file")
    pages_read: int | None = Field(None, description="Pages that were checked; less than `pages` for a long PDF")


class MedicineCandidate(BaseModel):
    name: str
    generic: str | None = None
    prob: float
    box: list[int] | None = Field(None, description="x0, y0, x1, y1 on the page (page mode)")


class HandwrittenWord(BaseModel):
    text: str
    confidence: float | None = None
    lexicon_match: str | None = Field(None, description="Close match in the medicine/word lexicon, if any")
    box: list[int] | None = None
    medicine: MedicineCandidate | None = None


class HandwritingResult(BaseModel):
    doc_id: str
    mode: str
    text: str | None = None
    confidence: float | None = None
    lexicon_match: str | None = None
    words: list[HandwrittenWord] = []
    medicines: list[MedicineCandidate] = Field([], description="Page mode: brand names the classifier is sure of")
    medicine_candidates: list[MedicineCandidate] = Field([], description="Word/medicine mode: top-5 brands")
    disclaimer: str = "Handwriting reading is approximate; a reviewer must check medicine names."


# ---------- v0.1.0 signals & output ----------
class Signal(BaseModel):
    code: str = Field(..., description="Machine code, e.g. HOSPITAL_MISMATCH")
    severity: float = Field(..., ge=0, le=1)
    message_en: str
    message_bn: str
    evidence: dict = {}


class CaseMatch(BaseModel):
    campaign_id: str
    score: float
    relation: str = Field(..., description="same_case_consistent | document_reuse | payment_shared | similar_text")
    shared: list[str] = Field([], description="Facts the two campaigns share (same hospital, payment, document...)")
    reasons: list[str] = Field([], description="Why the matcher chose this relation (SHAP contributions)")


class AnalysisResult(BaseModel):
    campaign_id: str
    risk_level: RiskLevel
    risk_score: float = Field(..., ge=0, le=1)
    claim_fields: ExtractedFields
    documents: list[DocumentResult]
    signals: list[Signal]
    case_matches: list[CaseMatch]
    model_versions: dict[str, str]
    disclaimer: str = "AI-assisted signals only. Final decision is made by an authorized human reviewer."


# ---------- v0.6.0 jobs and decisions ----------
class Job(BaseModel):
    job_id: str
    campaign_id: str
    state: Literal["queued", "running", "done", "failed", "replaced"] = Field(..., description="replaced: a newer version of the campaign was sent")
    attempts: int
    created: str
    changed: str
    result: AnalysisResult | None = Field(None, description="Only when state is done")
    error: str | None = None


class DecisionIn(BaseModel):
    """What the verifier found out. No names and no free text: keep the note of the verifier in the backend."""
    model_config = ConfigDict(extra="forbid")

    outcome: Literal["genuine", "faulty", "unsure"] = Field(..., description="The appeal itself. A rejected campaign is not always faulty")
    wrong_signals: list[Annotated[str, Field(pattern=r"^[A-Z_]{1,60}$")]] = Field([], max_length=30, description="Codes of signals that were not true")


# ---------- v0.2.0 SOTA engine schemas ----------
class AttestationPayload(BaseModel):
    """Cryptographic/moderator HMAC-SHA256 attestation for verified benign links."""
    campaign_id: str
    linked_campaign_id: str
    moderator_id: str
    issued_at: str
    nonce: str | None = None
    signature_hex: str = Field(..., description="HMAC-SHA256 hex digest authenticating this benign link")


class MonceTriRequest(BaseModel):
    """Input payload for MoNCE-Tri v3 monotonic scoring + Mondrian conformal HITL triage.

    Takes ready-made scores only. Unknown fields are refused: a campaign with text and documents sent here used to be
    answered with AUTO_APPROVE because nothing in it was read. Send campaigns to /v1/analyze/campaign.
    """
    model_config = ConfigDict(extra="forbid")

    campaign_id: str
    script: Literal["bangla", "latin"] = "bangla"
    document_reuse_score: float = Field(0.0, ge=0.0, le=1.0)
    payment_redirect_prob: float = Field(0.0, ge=0.0, le=1.0)
    payment_shared_score: float = Field(0.0, ge=0.0, le=1.0)
    hospital_mismatch_score: float = Field(0.0, ge=0.0, le=1.0)
    patient_name_mismatch_score: float = Field(0.0, ge=0.0, le=1.0)
    diagnosis_mismatch_score: float = Field(0.0, ge=0.0, le=1.0)
    amount_inflation_score: float = Field(0.0, ge=0.0, le=1.0)
    ocr_mismatch_score: float = Field(0.0, ge=0.0, le=1.0)
    duplicate_appeal_score: float = Field(0.0, ge=0.0, le=1.0)
    no_evidence_score: float = Field(0.0, ge=0.0, le=1.0)
    benign_link_strength: float = Field(0.0, ge=0.0, le=1.0)
    attestation: AttestationPayload | None = None
    signals: list[Signal] = Field(default_factory=list, description="Optional v0.1.0 Signal objects to fuse")


class MonceTriResponse(BaseModel):
    campaign_id: str
    engine: str = "monce_tri_v3"
    risk_score: float = Field(..., ge=0.0, le=1.0)
    risk_level: RiskLevel
    triage_decision: TriageDecision
    script: str
    alpha: float = 0.03
    conformal_thresholds: dict[str, float]
    benign_link_attestation_valid: bool
    benign_discount_applied: float = Field(0.0, ge=0.0)
    sybil_attack_blocked: bool = False
    feature_contributions: dict[str, float] = Field(default_factory=dict)
    disclaimer: str = "AI-assisted MoNCE-Tri v3 triage signal. Final decision is made by an authorized human reviewer."


class CwAlgCandidate(BaseModel):
    term: str
    generic: str | None = None
    weighted_distance: float
    similarity: float


class CwAlgRequest(BaseModel):
    raw_text: str = Field(..., description="Raw handwritten OCR token or medicine name")
    ocr_confidence: float = Field(0.75, ge=0.0, le=1.0)
    extra_lexicon: list[str] = Field(default_factory=list, description="Optional additional brand names")
    top_k: int = Field(3, ge=1, le=10)


class CwAlgResponse(BaseModel):
    raw_text: str
    resolved_text: str | None = None
    generic_name: str | None = None
    calibrated_confidence: float = Field(..., ge=0.0, le=1.0)
    oov_abstained: bool
    triage_decision: ClinicalOcrTriage
    weighted_edit_distance: float | None = None
    candidates: list[CwAlgCandidate] = Field(default_factory=list)
    engine: str = "cw_alg_v3"
    disclaimer: str = "Handwriting OCR triage is assistive; a pharmacist or reviewer must confirm prescriptions."


class SnrGateRequest(BaseModel):
    pair_features: dict[str, float] = Field(default_factory=dict)
    predicted_relation: str | None = Field(None, description="Optional pre-computed relation to gate")
    predicted_prob: float | None = Field(None, ge=0.0, le=1.0, description="Optional pre-computed probability")
    payment_redirect_min_prob: float = Field(0.994, ge=0.0, le=1.0)
    fast_mode: str | None = Field("single_t20", description="Inference mode: None or 'single_t20'")


class SnrGateResponse(BaseModel):
    accepted: bool
    relation: str | None = None
    probability: float = Field(0.0, ge=0.0, le=1.0)
    pruned_reason: str | None = None
    payment_redirect_min_prob: float
    fast_mode: str | None = None
    reasons: list[str] = Field(default_factory=list)


class SotaHealthResponse(BaseModel):
    status: str = "ok"
    service_version: str = "0.6.0"
    engines: dict[str, str]
    active_defenses: list[str]
    benchmarks: dict[str, dict[str, Any]]
