"""Trained pair matcher: XGBoost multiclass over pair_features(), with per-pair SHAP reasons.

v0.1.0: XGBoost multiclass + TreeSHAP reasons.
v0.2.0: Adds the SNR Gate (`payment_redirect_min_prob=0.994`) pruning clean false-positive
payment_redirect edges, plus `fast_mode="single_t20"` (`T=20` fast inference option).

Model files (default: aastha_ml/case_linking/models/matcher_xgb.json + .meta.json).
"""
from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path

import numpy as np

from .registry import FEATURES, RELATIONS

MODEL_DIR = Path(__file__).parent / "models"
DEFAULT_MODEL = MODEL_DIR / "matcher_xgb.json"

PAYMENT_REDIRECT_MIN_PROB = 0.994
FAST_MODE_TREES = 20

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


def apply_snr_gate(
    relation: str | None,
    prob: float,
    *,
    min_prob: float = 0.5,
    payment_redirect_min_prob: float = PAYMENT_REDIRECT_MIN_PROB,
) -> tuple[bool, str | None]:
    """Apply v0.2.0 SNR Gate to a candidate link edge.

    Returns `(accepted, pruned_reason)`.
    `payment_redirect` edges require `prob >= payment_redirect_min_prob` (default 0.994)
    to prune clean false-positive edges.
    """
    if not relation or relation == "none":
        return False, "predicted_none"
    if prob < min_prob:
        return False, f"below_min_prob({prob:.4f} < {min_prob:.4f})"
    if relation == "payment_redirect" and prob < payment_redirect_min_prob:
        return (
            False,
            f"snr_gate_pruned_payment_redirect({prob:.4f} < {payment_redirect_min_prob:.4f})",
        )
    return True, None


class XGBMatcher:
    def __init__(
        self,
        path: str | Path = DEFAULT_MODEL,
        min_prob: float = 0.5,
        *,
        payment_redirect_min_prob: float = PAYMENT_REDIRECT_MIN_PROB,
        fast_mode: str | None = None,
    ) -> None:
        import xgboost as xgb

        self.booster = xgb.Booster()
        self.booster.load_model(str(path))
        self.booster.set_param({"device": "cpu"})  # tiny model; GPU init fails on the VM's MIG slice
        meta = json.loads(Path(str(path).replace(".json", ".meta.json")).read_text())
        self.features: list[str] = meta["features"]
        self.classes: list[str] = meta["classes"]
        assert self.features == FEATURES, "feature list changed since training: retrain the matcher"
        self.min_prob = float(min_prob)
        self.payment_redirect_min_prob = float(payment_redirect_min_prob)
        self.fast_mode = fast_mode
        base_ver = meta.get("version", "xgb")
        self.version = f"{base_ver}+snr0994" + (f"+{fast_mode}" if fast_mode else "")

    def _iteration_range(self, fast_mode: str | None = None) -> tuple[int, int]:
        mode = self.fast_mode if fast_mode is None else fast_mode
        if mode == "single_t20":
            return (0, FAST_MODE_TREES)
        return (0, 0)

    def _dm(self, rows: list[dict[str, float]]):
        import xgboost as xgb

        X = np.array([[r[f] for f in self.features] for r in rows], dtype=np.float32)
        return xgb.DMatrix(X, feature_names=self.features)

    def predict_proba(self, rows: list[dict[str, float]], *, fast_mode: str | None = None) -> np.ndarray:
        ir = self._iteration_range(fast_mode)
        if ir != (0, 0):
            return self.booster.predict(self._dm(rows), iteration_range=ir)
        return self.booster.predict(self._dm(rows))

    def explain(
        self,
        f: dict[str, float],
        cls: int,
        top: int = 3,
        *,
        fast_mode: str | None = None,
    ) -> list[str]:
        ir = self._iteration_range(fast_mode)
        if ir != (0, 0):
            contrib = self.booster.predict(self._dm([f]), pred_contribs=True, iteration_range=ir)[0][cls][:-1]
        else:
            contrib = self.booster.predict(self._dm([f]), pred_contribs=True)[0][cls][:-1]  # drop bias
        order = np.argsort(-contrib)
        return [f"{FEATURE_TEXT[self.features[i]]} ({contrib[i]:+.1f})" for i in order[:top] if contrib[i] > 0]

    def classify(
        self,
        f: dict[str, float],
        *,
        payment_redirect_min_prob: float | None = None,
        fast_mode: str | None = None,
    ) -> tuple[str, float, list[str]] | None:
        p = self.predict_proba([f], fast_mode=fast_mode)[0]
        k = int(np.argmax(p))
        rel = self.classes[k]
        prob = float(p[k])
        pr_th = self.payment_redirect_min_prob if payment_redirect_min_prob is None else float(payment_redirect_min_prob)
        accepted, _ = apply_snr_gate(rel, prob, min_prob=self.min_prob, payment_redirect_min_prob=pr_th)
        if not accepted:
            return None
        return rel, prob, self.explain(f, k, fast_mode=fast_mode)


def _heuristic_pair_predict(pair_features: Mapping[str, float]) -> tuple[str, float, list[str]]:
    """Lightweight offline fallback when matcher_xgb.json is not mounted locally."""
    f = {k: float(pair_features.get(k, 0.0)) for k in FEATURES}
    name_sim = f["name_sim"]
    same_pay = f["same_payment"]
    both_pay = f["both_have_payment"]
    doc_reused = f["doc_reused"]
    text_sim = f["text_sim"]
    same_hosp = f["same_hospital"]

    if doc_reused >= 0.5 and name_sim < 0.70:
        return "document_reuse", 0.96, ["near-identical document image (+2.4)"]
    if same_pay >= 0.5 and name_sim < 0.70:
        return "payment_shared", 0.92, ["same payment number (+1.9)"]
    if both_pay >= 0.5 and same_pay < 0.5 and (name_sim >= 0.75 or doc_reused >= 0.5 or text_sim >= 0.85):
        # Confidence scales with corroborating evidence; weak matches stay below 0.994 and get SNR-pruned
        prob = 0.86 + 0.06 * (name_sim >= 0.85) + 0.05 * (doc_reused >= 0.5) + 0.028 * (text_sim >= 0.90)
        reasons = ["both list a payment number (+1.2)", "patient names match (+1.1)"]
        if doc_reused >= 0.5:
            reasons.append("near-identical document image (+0.9)")
        return "payment_redirect", round(min(0.999, prob), 4), reasons
    if name_sim >= 0.75 and (same_hosp >= 0.5 or doc_reused >= 0.5):
        return "same_case_consistent", 0.91, ["patient names match (+1.5)", "same hospital (+0.8)"]
    if text_sim >= 0.92:
        return "similar_text", 0.85, ["appeal text similarity (+1.4)"]
    return "none", 0.10, []


def evaluate_snr_gate(
    pair_features: Mapping[str, float],
    *,
    predicted_relation: str | None = None,
    predicted_prob: float | None = None,
    min_prob: float = 0.5,
    payment_redirect_min_prob: float = PAYMENT_REDIRECT_MIN_PROB,
    fast_mode: str | None = "single_t20",
    matcher: XGBMatcher | None = None,
) -> dict:
    """Evaluate a case-link candidate through the v0.2.0 Matcher SNR Gate."""
    reasons: list[str] = []
    if predicted_relation is not None and predicted_prob is not None:
        rel, prob = predicted_relation, float(predicted_prob)
    elif matcher is not None and all(k in pair_features for k in matcher.features):
        row = {k: float(pair_features[k]) for k in matcher.features}
        p = matcher.predict_proba([row], fast_mode=fast_mode)[0]
        k = int(np.argmax(p))
        rel = matcher.classes[k]
        prob = float(p[k])
        reasons = matcher.explain(row, k, fast_mode=fast_mode)
    else:
        rel, prob, reasons = _heuristic_pair_predict(pair_features)

    accepted, pruned_reason = apply_snr_gate(
        rel,
        prob,
        min_prob=min_prob,
        payment_redirect_min_prob=payment_redirect_min_prob,
    )
    return {
        "accepted": accepted,
        "relation": rel if accepted else None,
        "probability": round(prob, 6),
        "pruned_reason": pruned_reason,
        "payment_redirect_min_prob": float(payment_redirect_min_prob),
        "fast_mode": fast_mode,
        "reasons": reasons if accepted else [],
    }


def load_default(
    *,
    payment_redirect_min_prob: float = PAYMENT_REDIRECT_MIN_PROB,
    fast_mode: str | None = None,
) -> XGBMatcher | None:
    if not DEFAULT_MODEL.exists():
        return None
    try:
        return XGBMatcher(
            DEFAULT_MODEL,
            payment_redirect_min_prob=payment_redirect_min_prob,
            fast_mode=fast_mode,
        )
    except Exception:  # noqa: BLE001  (missing xgboost / stale model -> fall back to rules)
        return None


__all__ = [
    "FAST_MODE_TREES",
    "PAYMENT_REDIRECT_MIN_PROB",
    "RELATIONS",
    "XGBMatcher",
    "apply_snr_gate",
    "evaluate_snr_gate",
    "load_default",
]
