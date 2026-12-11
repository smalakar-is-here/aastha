"""Trained pair matcher: XGBoost multiclass over pair_features(), with per-pair SHAP reasons.

Reasons come from XGBoost's built-in TreeSHAP (pred_contribs=True): for the predicted relation,
the features that pushed the score up the most are reported as human-readable reasons, e.g.
"same payment number (+2.1)". No dependency on the separate `shap` package at serving time.

Model files (default: aastha_ml/case_linking/models/matcher_xgb.json + .meta.json).
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from .registry import FEATURES, RELATIONS

MODEL_DIR = Path(__file__).parent / "models"
DEFAULT_MODEL = MODEL_DIR / "matcher_xgb.json"

FEATURE_TEXT = {
    "name_sim": "patient names match",
    "name_vs_other_docs": "patient name matches the other campaign's documents",
    "same_hospital": "same hospital",
    "same_diagnosis": "same diagnosis",
    "same_payment": "same payment number",
    "both_have_payment": "both list a payment number",
    "min_doc_hamming": "document image similarity",
    "doc_reused": "near-identical document image",
    "text_sim": "appeal text similarity",
    "amount_ratio": "similar requested amount",
    "cross_source": "posted on different platforms",
    "a_has_docs": "has supporting documents",
}


class XGBMatcher:
    def __init__(self, path: str | Path = DEFAULT_MODEL, min_prob: float = 0.5) -> None:
        import xgboost as xgb
        self.booster = xgb.Booster()
        self.booster.load_model(str(path))
        self.booster.set_param({"device": "cpu"})  # tiny model; GPU init fails on the VM's MIG slice
        meta = json.loads(Path(str(path).replace(".json", ".meta.json")).read_text())
        self.features: list[str] = meta["features"]
        self.classes: list[str] = meta["classes"]
        assert self.features == FEATURES, "feature list changed since training: retrain the matcher"
        self.min_prob = min_prob
        self.version = meta.get("version", "xgb")

    def _dm(self, rows: list[dict[str, float]]):
        import xgboost as xgb
        X = np.array([[r[f] for f in self.features] for r in rows], dtype=np.float32)
        return xgb.DMatrix(X, feature_names=self.features)

    def predict_proba(self, rows: list[dict[str, float]]) -> np.ndarray:
        return self.booster.predict(self._dm(rows))

    def explain(self, f: dict[str, float], cls: int, top: int = 3) -> list[str]:
        contrib = self.booster.predict(self._dm([f]), pred_contribs=True)[0][cls][:-1]  # drop bias
        order = np.argsort(-contrib)
        return [f"{FEATURE_TEXT[self.features[i]]} ({contrib[i]:+.1f})" for i in order[:top] if contrib[i] > 0]

    def classify(self, f: dict[str, float]) -> tuple[str, float, list[str]] | None:
        p = self.predict_proba([f])[0]
        k = int(np.argmax(p))
        rel = self.classes[k]
        if rel == "none" or p[k] < self.min_prob:
            return None
        return rel, float(p[k]), self.explain(f, k)


def load_default() -> XGBMatcher | None:
    if not DEFAULT_MODEL.exists():
        return None
    try:
        return XGBMatcher(DEFAULT_MODEL)
    except Exception:  # noqa: BLE001  (missing xgboost / stale model -> fall back to rules)
        return None


__all__ = ["XGBMatcher", "load_default", "RELATIONS"]
