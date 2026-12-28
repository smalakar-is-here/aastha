"""Claim-vs-evidence consistency checks + hybrid risk scoring with bilingual reasons.

v0.1.0: transparent noisy-OR rule weights (`engine="noisy_or_v0"`).
v0.2.0: MoNCE-Tri v3 monotonic inductive scorer (`engine="monce_tri_v3"`, default) with
zero positive monotonicity violations and verified-attestation-only benign-link discounts.
"""
from __future__ import annotations

from ..common.schemas import (
    CaseMatch,
    DocType,
    DocumentResult,
    ExtractedFields,
    RiskLevel,
    Signal,
)
from .monce_tri import MonceTriScorer

AMOUNT_TOLERANCE = 0.15  # claim may exceed documented cost by up to 15% (travel, medicine) before flagging
LEVELS = [(0.6, RiskLevel.high), (0.3, RiskLevel.review), (0.0, RiskLevel.low)]

_COST_DOCS = {DocType.cost_estimate, DocType.invoice}
_DEFAULT_MONCE_TRI = MonceTriScorer()


def _names(values: set[str]) -> str:
    return ", ".join(f"'{v}'" for v in sorted(values))


def _fmt(v: float) -> str:
    return f"BDT {v:,.0f}"


def consistency_signals(claim: ExtractedFields, docs: list[DocumentResult]) -> list[Signal]:
    sig: list[Signal] = []
    if not docs:
        return [Signal(code="NO_EVIDENCE", severity=0.5,
                       message_en="No supporting documents were provided.",
                       message_bn="কোনো সহায়ক নথি দেওয়া হয়নি।")]

    doc_hosp = {d.fields.hospital for d in docs if d.fields.hospital}
    if claim.hospital and doc_hosp and claim.hospital not in doc_hosp:
        sig.append(Signal(code="HOSPITAL_MISMATCH", severity=0.7,
                          message_en=f"Appeal names '{claim.hospital}' but documents are from {_names(doc_hosp)}.",
                          message_bn=f"আবেদনে '{claim.hospital}' উল্লেখ আছে, কিন্তু নথিগুলো {_names(doc_hosp)} থেকে।",
                          evidence={"claim": claim.hospital, "documents": sorted(doc_hosp)}))
    if len(doc_hosp) > 1:
        sig.append(Signal(code="DOCS_DIFFERENT_HOSPITALS", severity=0.3,
                          message_en=f"Documents come from different hospitals: {_names(doc_hosp)}.",
                          message_bn=f"নথিগুলো ভিন্ন ভিন্ন হাসপাতালের: {_names(doc_hosp)}।",
                          evidence={"documents": sorted(doc_hosp)}))

    cost = [d.fields.amount_bdt for d in docs if d.doc_type in _COST_DOCS and d.fields.amount_bdt]
    if claim.amount_bdt and cost:
        documented = max(cost)
        if claim.amount_bdt > documented * (1 + AMOUNT_TOLERANCE):
            ratio = claim.amount_bdt / documented
            sig.append(Signal(code="AMOUNT_EXCEEDS_EVIDENCE", severity=min(0.9, 0.4 + 0.2 * (ratio - 1)),
                              message_en=f"Requested {_fmt(claim.amount_bdt)} but documents show {_fmt(documented)} ({ratio:.1f}x).",
                              message_bn=f"চাওয়া হয়েছে {_fmt(claim.amount_bdt)}, কিন্তু নথিতে আছে {_fmt(documented)} ({ratio:.1f} গুণ)।",
                              evidence={"claimed": claim.amount_bdt, "documented": documented, "ratio": round(ratio, 2)}))
    elif claim.amount_bdt and not cost:
        sig.append(Signal(code="NO_COST_DOCUMENT", severity=0.25,
                          message_en="No cost estimate or invoice supports the requested amount.",
                          message_bn="চাওয়া টাকার পরিমাণের পক্ষে কোনো খরচের হিসাব বা ইনভয়েস নেই।"))

    doc_names = {d.fields.patient_name for d in docs if d.fields.patient_name}
    if claim.patient_name and doc_names:
        from ..common.names import name_similarity
        best = round(100 * max(name_similarity(claim.patient_name, n) for n in doc_names))
        if best < 75:
            sig.append(Signal(code="PATIENT_NAME_MISMATCH", severity=0.6,
                              message_en=f"Patient '{claim.patient_name}' does not match names on documents {_names(doc_names)}.",
                              message_bn=f"রোগীর নাম '{claim.patient_name}' নথির নামের {_names(doc_names)} সাথে মেলে না।",
                              evidence={"claim": claim.patient_name, "documents": sorted(doc_names), "similarity": best}))

    doc_diag = {d.fields.diagnosis for d in docs if d.fields.diagnosis}
    if claim.diagnosis and doc_diag and claim.diagnosis not in doc_diag:
        sig.append(Signal(code="DIAGNOSIS_MISMATCH", severity=0.5,
                          message_en=f"Appeal mentions '{claim.diagnosis}' but documents indicate {_names(doc_diag)}.",
                          message_bn=f"আবেদনে '{claim.diagnosis}' বলা হয়েছে, কিন্তু নথিতে {_names(doc_diag)}।",
                          evidence={"claim": claim.diagnosis, "documents": sorted(doc_diag)}))
    return sig


def linking_signals(matches: list[CaseMatch]) -> list[Signal]:
    sig = []
    for m in matches:
        if m.relation == "document_reuse":
            sig.append(Signal(code="DOCUMENT_REUSED", severity=0.85,
                              message_en=f"A document is identical to one in campaign {m.campaign_id} for a different person.",
                              message_bn=f"একটি নথি অন্য ব্যক্তির ক্যাম্পেইন {m.campaign_id}-এর নথির সাথে হুবহু মিলে যায়।",
                              evidence=m.model_dump()))
        elif m.relation == "payment_shared":
            sig.append(Signal(code="PAYMENT_SHARED", severity=0.6,
                              message_en=f"Same payment number is used by campaign {m.campaign_id} for a different patient.",
                              message_bn=f"একই পেমেন্ট নম্বর ভিন্ন রোগীর ক্যাম্পেইন {m.campaign_id}-এ ব্যবহৃত হয়েছে।",
                              evidence=m.model_dump()))
        elif m.relation == "payment_redirect":
            sig.append(Signal(code="PAYMENT_REDIRECT", severity=0.65,
                              message_en=f"Same patient as campaign {m.campaign_id}, but donations go to a different payment number.",
                              message_bn=f"ক্যাম্পেইন {m.campaign_id}-এর একই রোগী, কিন্তু টাকা পাঠাতে বলা হচ্ছে ভিন্ন নম্বরে।",
                              evidence=m.model_dump()))
        elif m.relation == "similar_text":
            sig.append(Signal(code="DUPLICATE_APPEAL", severity=0.35,
                              message_en=f"Appeal text is a near-duplicate of campaign {m.campaign_id}.",
                              message_bn=f"আবেদনের লেখা ক্যাম্পেইন {m.campaign_id}-এর প্রায় হুবহু।",
                              evidence=m.model_dump()))
        elif m.relation == "same_case_consistent":
            sig.append(Signal(code="LINKED_SAME_CASE", severity=0.0,
                              message_en=f"Likely the same patient as campaign {m.campaign_id} with consistent details (informational).",
                              message_bn=f"সম্ভবত ক্যাম্পেইন {m.campaign_id}-এর একই রোগী, তথ্য সামঞ্জস্যপূর্ণ (তথ্যমূলক)।",
                              evidence=m.model_dump()))
    return sig


def copied_appeal(copies: list[str], matches: list[CaseMatch], numbers_known: bool) -> tuple[Signal, list[CaseMatch]]:
    """A fixed rule beside the models: same words, but another payment number or patient. Gives the signal and the links not reported yet."""
    known = {m.campaign_id for m in matches}
    new = [CaseMatch(campaign_id=c, score=1.0, relation="similar_text", shared=["appeal_text"],
                     reasons=["same words, another payment number" if numbers_known else "same words, another patient"]) for c in copies if c not in known]
    more = len(copies) - 1
    en, bn = (("another payment number", "পেমেন্ট নম্বর ভিন্ন") if numbers_known else
              ("another patient, and a payment number is missing", "রোগী ভিন্ন এবং একটি পেমেন্ট নম্বর নেই"))
    return Signal(code="COPIED_APPEAL", severity=0.6,
                  message_en=f"The appeal has the same words as campaign {copies[0]}{f' and {more} more' if more else ''}, but {en}.",
                  message_bn=f"আবেদনের লেখা ক্যাম্পেইন {copies[0]}{f' ও আরও {more}টির' if more else '-এর'} সাথে মিলে যায়, কিন্তু {bn}।",
                  evidence={"campaign_ids": copies}), new


def nothing_to_check(docs: list[DocumentResult]) -> bool:
    """No document, or none in which a name, hospital, amount or illness was found: the claim was not checked at all."""
    return not any(f.patient_name or f.hospital or f.amount_bdt or f.diagnosis for f in (d.fields for d in docs))


def _score_noisy_or(signals: list[Signal]) -> tuple[float, RiskLevel]:
    """Legacy v0.1.0 Noisy-OR combination."""
    p_clean = 1.0
    for s in signals:
        p_clean *= 1 - s.severity
    risk = round(1 - p_clean, 3)
    level = next(lv for th, lv in LEVELS if risk >= th)
    return risk, level


def score(
    signals: list[Signal],
    engine: str = "monce_tri_v3",
    *,
    benign_link_strength: float = 0.0,
    benign_link_attestation_valid: bool = False,
) -> tuple[float, RiskLevel]:
    """Score warning signals via MoNCE-Tri v3 (default) or legacy noisy_or_v0."""
    if engine == "noisy_or_v0":
        return _score_noisy_or(signals)
    if engine == "monce_tri_v3":
        return _DEFAULT_MONCE_TRI.score_signals(
            signals,
            benign_link_strength=benign_link_strength,
            benign_link_attestation_valid=benign_link_attestation_valid,
        )
    raise ValueError(f"Unsupported risk scoring engine: {engine!r}")
