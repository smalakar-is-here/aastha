"""Request/response schemas for the Aastha ML service (API contract v1)."""
from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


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


# ---------- inputs ----------
class DocumentIn(BaseModel):
    doc_id: str
    doc_type: DocType = DocType.other
    text: Optional[str] = Field(None, description="Pre-extracted text; if absent, OCR runs on image_b64")
    image_b64: Optional[str] = Field(None, description="Base64 image of the document (png/jpg)")


class CampaignIn(BaseModel):
    campaign_id: str
    category: Category = Category.medical
    source: str = Field("aastha", description="aastha | facebook | other platform name")
    text: str = Field(..., description="Appeal text (Bangla / English / Banglish)")
    payment_number: Optional[str] = Field(None, description="bKash/Nagad number; HMAC-ed, never stored raw")
    documents: list[DocumentIn] = []
    images: list[str] = Field([], description="Base64 photos attached to the appeal")


class HandwritingIn(BaseModel):
    doc_id: str
    image_b64: str = Field(..., description="Base64 photo: a whole prescription page or one word crop")
    mode: str = Field("auto", description="auto | page | word | medicine (medicine = crop of one brand name)")


# ---------- extracted fields ----------
class ExtractedFields(BaseModel):
    patient_name: Optional[str] = None
    hospital: Optional[str] = None
    amount_bdt: Optional[float] = None
    diagnosis: Optional[str] = None
    date: Optional[str] = None
    phone_hmac: Optional[str] = None


class DocumentResult(BaseModel):
    doc_id: str
    doc_type: DocType
    fields: ExtractedFields
    phash: Optional[str] = None
    ocr_confidence: Optional[float] = None


class MedicineCandidate(BaseModel):
    name: str
    generic: Optional[str] = None
    prob: float
    box: Optional[list[int]] = Field(None, description="x0, y0, x1, y1 on the page (page mode)")


class HandwrittenWord(BaseModel):
    text: str
    confidence: Optional[float] = None
    lexicon_match: Optional[str] = Field(None, description="Close match in the medicine/word lexicon, if any")
    box: Optional[list[int]] = None
    medicine: Optional[MedicineCandidate] = None


class HandwritingResult(BaseModel):
    doc_id: str
    mode: str
    text: Optional[str] = None
    confidence: Optional[float] = None
    lexicon_match: Optional[str] = None
    words: list[HandwrittenWord] = []
    medicines: list[MedicineCandidate] = Field([], description="Page mode: brand names the classifier is sure of")
    medicine_candidates: list[MedicineCandidate] = Field([], description="Word/medicine mode: top-5 brands")
    disclaimer: str = "Handwriting reading is approximate; a reviewer must check medicine names."


# ---------- signals & output ----------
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
