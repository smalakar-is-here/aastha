"""Unit tests for v0.3.0 Online Drift Monitor & Adaptive Conformal Inference (ACI).

Verifies:
1. PopulationStabilityMonitor: PSI ~ 0 on identical distributions, WARNING on moderate
   shift, and CRITICAL_DRIFT (PSI > 0.25) on flood-surge shifted distributions.
2. BilingualParityTracker: v0.2.0 baseline anchor (Bangla 1.06%, Latin 1.43%, gap -0.26 pp),
   nominal parity under balanced streams, and alert trigger when |gap| > 1.5 pp.
3. AdaptiveConformalUpdater: Gibbs & Candes ACI formula per script stratum, strict
   clipping bounds [0.005, 0.15] during 1,000/day flood surges, and Mondrian triage
   recalibration integration.
"""
from __future__ import annotations

import numpy as np
import pytest

from aastha_ml.risk.drift_monitor import (
    ACI_ALPHA_MAX,
    ACI_ALPHA_MIN,
    DEFAULT_MAX_PARITY_GAP_PP,
    V020_BASELINE_BANGLA_FPR,
    V020_BASELINE_GAP_PP,
    V020_BASELINE_LATIN_FPR,
    AdaptiveConformalUpdater,
    BilingualParityTracker,
    DriftStatus,
    PopulationStabilityMonitor,
)
from aastha_ml.risk.monce_tri import MondrianConformalTriage


# ---------- 1. PopulationStabilityMonitor (PSI) ----------
def test_psi_near_zero_on_identical_distribution():
    rng = np.random.default_rng(42)
    baseline = rng.beta(2.0, 5.0, size=2000)

    monitor = PopulationStabilityMonitor(baseline, n_bins=10)
    report = monitor.compute_psi(baseline)

    assert report.psi == pytest.approx(0.0, abs=1e-9)
    assert report.status == DriftStatus.NOMINAL
    assert report.n_baseline == 2000
    assert report.n_live == 2000


def test_psi_nominal_on_same_generating_distribution():
    rng = np.random.default_rng(101)
    baseline = rng.beta(2.0, 5.0, size=3000)
    live = rng.beta(2.0, 5.0, size=3000)

    monitor = PopulationStabilityMonitor(baseline, n_bins=10)
    report = monitor.compute_psi(live)

    assert report.psi < 0.10
    assert report.status == DriftStatus.NOMINAL


def test_psi_critical_drift_on_shifted_surge_distribution():
    rng = np.random.default_rng(2026)
    baseline = rng.beta(2.0, 6.0, size=2000)  # Pre-surge low-risk skew
    surge_live = rng.beta(5.0, 2.0, size=1000)  # 1,000/day flood surge upward risk shift

    monitor = PopulationStabilityMonitor(baseline, n_bins=10)
    report = monitor.compute_psi(surge_live)

    assert report.psi > 0.25
    assert report.status == DriftStatus.CRITICAL_DRIFT


def test_psi_warning_band_classification():
    monitor = PopulationStabilityMonitor(np.linspace(0.0, 1.0, 1000), n_bins=10)
    assert monitor.classify(0.05) == DriftStatus.NOMINAL
    assert monitor.classify(0.10) == DriftStatus.WARNING
    assert monitor.classify(0.18) == DriftStatus.WARNING
    assert monitor.classify(0.25) == DriftStatus.CRITICAL_DRIFT


def test_psi_rejects_empty_or_unfitted_inputs():
    monitor = PopulationStabilityMonitor()
    with pytest.raises(ValueError, match="no fitted baseline"):
        monitor.compute_psi([0.1, 0.2, 0.3])
    with pytest.raises(ValueError, match="non-empty"):
        PopulationStabilityMonitor([])
    with pytest.raises(ValueError, match="NaN"):
        PopulationStabilityMonitor([0.1, float("nan"), 0.5])


# ---------- 2. BilingualParityTracker ----------
def test_bilingual_parity_anchored_to_v020_baseline():
    tracker = BilingualParityTracker()
    report = tracker.evaluate()

    assert report.bangla_fpr == pytest.approx(V020_BASELINE_BANGLA_FPR)
    assert report.latin_fpr == pytest.approx(V020_BASELINE_LATIN_FPR)
    assert report.parity_gap_pp == pytest.approx(V020_BASELINE_GAP_PP)
    assert report.max_gap_pp == pytest.approx(DEFAULT_MAX_PARITY_GAP_PP)
    assert report.alert is False


def test_bilingual_parity_no_alert_within_tolerance():
    tracker = BilingualParityTracker(window_size=500, max_gap_pp=1.5)
    # Bangla FPR = 2.0% (4/200), Latin FPR = 1.0% (2/200) -> gap = +1.0 pp <= 1.5 pp
    for i in range(200):
        tracker.record("bangla", y_true=0, y_pred=1 if i < 4 else 0)
        tracker.record("latin", y_true=0, y_pred=1 if i < 2 else 0)
    # Fraud cases (y_true=1) must not pollute benign FPR windows
    tracker.record("bangla", y_true=1, y_pred=1)
    tracker.record("latin", y_true=1, y_pred=0)

    report = tracker.evaluate()
    assert report.bangla_negatives == 200
    assert report.latin_negatives == 200
    assert report.parity_gap_pp == pytest.approx(1.0, abs=1e-9)
    assert report.alert is False


def test_bilingual_parity_triggers_alert_above_1_5_pp():
    tracker = BilingualParityTracker(window_size=500, max_gap_pp=1.5)
    # Bangla FPR = 4.0% (8/200), Latin FPR = 1.0% (2/200) -> gap = +3.0 pp > 1.5 pp
    scripts = ["bn"] * 200 + ["en"] * 200
    y_true = [0] * 400
    y_pred = ([1] * 8 + [0] * 192) + ([1] * 2 + [0] * 198)

    report = tracker.update_batch(scripts, y_true, y_pred)
    assert report.bangla_fpr == pytest.approx(0.04)
    assert report.latin_fpr == pytest.approx(0.01)
    assert report.parity_gap_pp == pytest.approx(3.0, abs=1e-9)
    assert report.abs_parity_gap_pp == pytest.approx(3.0, abs=1e-9)
    assert report.alert is True


# ---------- 3. AdaptiveConformalUpdater (Gibbs & Candes ACI) ----------
def test_aci_exact_single_step_update_and_stratum_isolation():
    aci = AdaptiveConformalUpdater(alpha_target=0.03, gamma=0.005)

    # Error observed in Bangla -> alpha_t decreases: 0.03 + 0.005 * (0.03 - 1) = 0.02515
    res_bn = aci.update("bangla", err_t=1)
    assert res_bn.alpha_prev == pytest.approx(0.03)
    assert res_bn.alpha_next == pytest.approx(0.03 + 0.005 * (0.03 - 1.0))
    assert res_bn.clipped is False
    assert res_bn.step == 1

    # Latin stratum remains untouched until explicitly updated
    assert aci.get_alpha("latin") == pytest.approx(0.03)
    assert aci.get_step("latin") == 0

    # No error observed in Latin -> alpha_t increases: 0.03 + 0.005 * (0.03 - 0) = 0.03015
    res_la = aci.update("latin", err_t=0)
    assert res_la.alpha_next == pytest.approx(0.03 + 0.005 * 0.03)
    assert res_la.clipped is False


def test_aci_respects_lower_and_upper_clip_bounds_under_1000_day_surge():
    aci = AdaptiveConformalUpdater(
        alpha_target=0.03,
        gamma=0.01,
        alpha_min=ACI_ALPHA_MIN,
        alpha_max=ACI_ALPHA_MAX,
    )

    # Sustained miscoverage burst in Bangla -> must clamp strictly at 0.005
    for _ in range(1000):
        res = aci.update("bangla", err_t=1)
        assert ACI_ALPHA_MIN <= res.alpha_next <= ACI_ALPHA_MAX
    assert aci.get_alpha("bangla") == pytest.approx(ACI_ALPHA_MIN)
    assert res.clipped is True

    # Sustained zero-error streak in Latin -> must clamp strictly at 0.15
    for _ in range(1000):
        res = aci.update("latin", err_t=0)
        assert ACI_ALPHA_MIN <= res.alpha_next <= ACI_ALPHA_MAX
    assert aci.get_alpha("latin") == pytest.approx(ACI_ALPHA_MAX)
    assert res.clipped is True


def test_aci_recalibrates_mondrian_triage_per_script():
    rng = np.random.default_rng(7)
    aci = AdaptiveConformalUpdater(alpha_target=0.03, gamma=0.01)
    # Push Bangla alpha downward (stricter) and Latin alpha upward (looser)
    for _ in range(5):
        aci.update("bangla", err_t=1)
    for _ in range(100):
        aci.update("latin", err_t=0)

    assert aci.get_alpha("bangla") < aci.get_alpha("latin")

    n = 400
    scores = np.concatenate([rng.uniform(0.0, 0.5, n // 2), rng.uniform(0.5, 1.0, n // 2)])
    labels = [0] * (n // 2) + [1] * (n // 2)
    scripts = (["bangla", "latin"] * (n // 2))

    triage = MondrianConformalTriage(alpha=0.03)
    thresholds = aci.recalibrate_triage(triage, scores, labels, scripts)

    assert set(thresholds.keys()) == {"bangla", "latin"}
    for ql, qh in thresholds.values():
        assert 0.0 <= ql <= qh <= 1.0
