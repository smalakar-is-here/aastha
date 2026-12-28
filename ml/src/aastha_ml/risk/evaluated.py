"""Engine "evaluated": the link classifier and the risk scorer that were tested in paper version 8 (clean_eval_v8b).

The default of the service since 28 December 2026. AASTHA_ENGINE=standard, or Analyzer(engine="standard"), gives the engine of release 0.2.
  links  XGBoost over the 12 features of a pair of campaigns; a link is reported from probability 0.90 (set on validation data)
  risk   XGBoost over 14 inputs with monotone constraints: stronger evidence never lowers the score
  route  two cut-offs for appeals in Bangla and two for appeals in Latin letters, target 5% errors on each side

Both models learned from synthetic campaigns only. Their quality on real appeals is unknown, and their score is not the
probability of fraud. scripts/export_evaluated_models.py writes the files; tests/test_evaluated_engine.py compares the answers with
those of the evaluation.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from ..case_linking.matcher import FEATURE_TEXT
from ..case_linking.registry import FEATURES as PAIR_FEATURES
from ..case_linking.registry import shared_facts
from ..common.names import name_similarity
from ..common.schemas import (
    CaseMatch,
    DocType,
    DocumentResult,
    ExtractedFields,
    RiskLevel,
    Signal,
)

MODEL_DIR = Path(__file__).parent / "models"
SAME_NAME = 0.75  # two names at least this similar raise no warning (scorer.py)
SUSPICIOUS = ("document_reuse", "payment_shared", "payment_redirect")
CHECKS = ("hospital_mismatch", "documents_from_two_hospitals", "amount_excess", "amount_flag", "no_cost_document", "name_difference", "name_flag",
          "diagnosis_mismatch")
INPUTS = [*CHECKS, *(f"{k}_{r}" for r in SUSPICIOUS for k in ("p", "n"))]


def script_of(text: str) -> str:
    """'bangla' if most letters of the appeal are Bangla, else 'latin'."""
    letters = [c for c in text if c.isalpha()]
    return "bangla" if letters and 2 * sum("ঀ" <= c <= "৿" for c in letters) > len(letters) else "latin"


def evidence(claim: ExtractedFields, docs: list[DocumentResult]) -> tuple[float | None, float | None]:
    """Requested amount divided by the largest documented cost, and the similarity of the patient's names (None: not known)."""
    cost = [d.fields.amount_bdt for d in docs if d.doc_type in (DocType.cost_estimate, DocType.invoice) and d.fields.amount_bdt]
    names = [d.fields.patient_name for d in docs if d.fields.patient_name]
    return (claim.amount_bdt / max(cost) if claim.amount_bdt and cost else None,
            max(name_similarity(claim.patient_name, n) for n in names) if claim.patient_name and names else None)


class EvaluatedEngine:
    def __init__(self, folder: str | Path = MODEL_DIR) -> None:
        import xgboost as xgb

        folder = Path(folder)
        self.meta = json.loads((folder / "evaluated.meta.json").read_text(encoding="utf-8"))
        if self.meta["pair_features"] != PAIR_FEATURES or self.meta["inputs"] != INPUTS:
            raise RuntimeError("the inputs of the evaluated models have changed: export or train them again")
        self._xgb, self.classes, self.min_prob = xgb, self.meta["classes"], self.meta["min_probability"]
        self.links, self.risk = xgb.Booster(), xgb.Booster()
        self.links.load_model(str(folder / "evaluated_links.json"))
        self.risk.load_model(str(folder / "evaluated_risk.json"))
        for m in (self.links, self.risk):
            m.set_param({"device": "cpu", "nthread": 1})
        self.versions = {"matcher": "xgb_links_paper_v8", "risk": "xgb_monotone_paper_v8"}

    # ---------- links ----------
    def probabilities(self, rows: list[dict[str, float]]) -> np.ndarray:
        if not rows:
            return np.zeros((0, len(self.classes)))
        X = np.array([[r[f] for f in PAIR_FEATURES] for r in rows], dtype=np.float32)
        P = self.links.predict(self._xgb.DMatrix(X, feature_names=PAIR_FEATURES))
        # Without two payment numbers nobody can say that the number was changed. The model never saw such pairs and takes a missing
        # number for a different one, so an honest repeated appeal would be reported. What remains is: the same patient again.
        unknown, redirect = X[:, PAIR_FEATURES.index("both_have_payment")] == 0, self.classes.index("payment_redirect")
        P[unknown, self.classes.index("same_case_consistent")] += P[unknown, redirect]
        P[unknown, redirect] = 0.0
        return P

    def _reasons(self, row: dict[str, float], cls: int, top: int = 3) -> list[str]:
        X = np.array([[row[f] for f in PAIR_FEATURES]], dtype=np.float32)
        c = self.links.predict(self._xgb.DMatrix(X, feature_names=PAIR_FEATURES), pred_contribs=True)[0][cls][:-1]
        return [f"{FEATURE_TEXT[PAIR_FEATURES[i]]} ({c[i]:+.1f})" for i in np.argsort(-c)[:top] if c[i] > 0]

    def match(self, ids: list[str], rows: list[dict[str, float]]) -> tuple[list[CaseMatch], np.ndarray]:
        """The reported links, and the probabilities of all candidate pairs (the scorer uses unsure ones, too)."""
        P, out = self.probabilities(rows), []
        for cid, row, p in zip(ids, rows, P):
            k = int(p.argmax())
            if self.classes[k] != "none" and p[k] >= self.min_prob:
                out.append(CaseMatch(campaign_id=cid, score=round(float(p[k]), 3), relation=self.classes[k], shared=shared_facts(row), reasons=self._reasons(row, k)))
        return sorted(out, key=lambda m: -m.score), P

    # ---------- risk ----------
    def inputs(self, signals: list[Signal], amount_ratio: float | None, name_sim: float | None, P: np.ndarray, matches: list[CaseMatch]) -> list[float]:
        codes = {s.code for s in signals}
        x = [float("HOSPITAL_MISMATCH" in codes), float("DOCS_DIFFERENT_HOSPITALS" in codes), min(max(0.0, (amount_ratio or 1.0) - 1.0), 2.0),
             float("AMOUNT_EXCEEDS_EVIDENCE" in codes), float("NO_COST_DOCUMENT" in codes),
             0.0 if name_sim is None else max(0.0, 1 - name_sim / SAME_NAME), float("PATIENT_NAME_MISMATCH" in codes), float("DIAGNOSIS_MISMATCH" in codes)]
        for r in SUSPICIOUS:
            x += [float(P[:, self.classes.index(r)].max()) if len(P) else 0.0, float(min(3, sum(m.relation == r for m in matches)))]
        return x

    def score(self, x: list[float]) -> float:
        return float(self.risk.predict(self._xgb.DMatrix(np.array([x], dtype=np.float64)))[0])

    def route(self, score: float, text: str) -> RiskLevel:
        low, high = self.meta["route"][script_of(text)]
        return RiskLevel.low if score < low else RiskLevel.high if score > high else RiskLevel.review

