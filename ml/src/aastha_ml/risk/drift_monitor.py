"""Online Drift Monitoring & Adaptive Conformal Inference (ACI) for Project AASTHA.

Implements three production components for post-deployment reliability during
high-volume flood surges (1,000+ campaigns/day):

1. `PopulationStabilityMonitor`: Computes Population Stability Index (PSI) between
   baseline and live risk score distributions and classifies drift as
   `NOMINAL` (<0.10), `WARNING` (0.10-0.25), or `CRITICAL_DRIFT` (>=0.25).
2. `BilingualParityTracker`: Tracks rolling Bangla vs. Latin false positive rates
   anchored to the verified v0.2.0 baseline (Bangla 1.06%, Latin 1.43%, gap -0.26 pp)
   and raises an alert whenever the absolute parity gap exceeds 1.5 pp.
3. `AdaptiveConformalUpdater`: Gibbs & Candes (2021) style Adaptive Conformal
   Inference (ACI) updating per-script miscoverage levels via
   ``alpha_{t+1} = clip(alpha_t + gamma * (alpha_target - err_t), 0.005, 0.15)``.
"""
from __future__ import annotations

import math
from collections import deque
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import Enum

import numpy as np

from .monce_tri import MondrianConformalTriage

# Verified v0.2.0 bilingual FPR baseline metrics
V020_BASELINE_BANGLA_FPR: float = 0.0106  # 1.06%
V020_BASELINE_LATIN_FPR: float = 0.0143   # 1.43%
V020_BASELINE_GAP_PP: float = -0.26       # -0.26 percentage points
DEFAULT_MAX_PARITY_GAP_PP: float = 1.5    # Alert threshold in percentage points

# PSI decision thresholds
PSI_WARNING_THRESHOLD: float = 0.10
PSI_CRITICAL_THRESHOLD: float = 0.25

# ACI clipping bounds
ACI_ALPHA_MIN: float = 0.005
ACI_ALPHA_MAX: float = 0.15

SUPPORTED_SCRIPTS: tuple[str, ...] = ("bangla", "latin")


def normalize_script(script: str) -> str:
    """Normalize script identifiers to canonical strata ('bangla' or 'latin')."""
    s = (script or "bangla").strip().lower()
    if s in {"bn", "bangla", "bengali"}:
        return "bangla"
    if s in {"en", "latin", "english", "banglish"}:
        return "latin"
    raise ValueError(f"Unsupported script stratum: {script!r}")


class DriftStatus(str, Enum):
    """Operational drift severity levels based on PSI."""

    NOMINAL = "NOMINAL"
    WARNING = "WARNING"
    CRITICAL_DRIFT = "CRITICAL_DRIFT"


@dataclass(frozen=True)
class PSIReport:
    """Result of a Population Stability Index comparison."""

    psi: float
    status: DriftStatus
    n_baseline: int
    n_live: int
    bin_edges: tuple[float, ...]
    baseline_proportions: tuple[float, ...]
    live_proportions: tuple[float, ...]


class PopulationStabilityMonitor:
    """Computes Population Stability Index (PSI) on risk score distributions.

    Thresholds:
      - ``psi < 0.10`` -> ``DriftStatus.NOMINAL``
      - ``0.10 <= psi < 0.25`` -> ``DriftStatus.WARNING``
      - ``psi >= 0.25`` -> ``DriftStatus.CRITICAL_DRIFT``
    """

    def __init__(
        self,
        baseline_scores: Sequence[float] | None = None,
        *,
        n_bins: int = 10,
        strategy: str = "quantile",
        epsilon: float = 1e-6,
        warning_threshold: float = PSI_WARNING_THRESHOLD,
        critical_threshold: float = PSI_CRITICAL_THRESHOLD,
    ) -> None:
        if n_bins < 2:
            raise ValueError(f"n_bins must be >= 2, got {n_bins}")
        if strategy not in {"quantile", "uniform"}:
            raise ValueError(f"strategy must be 'quantile' or 'uniform', got {strategy!r}")
        if epsilon <= 0.0:
            raise ValueError(f"epsilon must be > 0, got {epsilon}")
        if not (0.0 < warning_threshold < critical_threshold):
            raise ValueError(
                f"Expected 0 < warning_threshold < critical_threshold, "
                f"got ({warning_threshold}, {critical_threshold})"
            )

        self.n_bins = int(n_bins)
        self.strategy = strategy
        self.epsilon = float(epsilon)
        self.warning_threshold = float(warning_threshold)
        self.critical_threshold = float(critical_threshold)

        self._bin_edges: np.ndarray | None = None
        self._baseline_props: np.ndarray | None = None
        self._n_baseline: int = 0

        if baseline_scores is not None:
            self.fit(baseline_scores)

    @staticmethod
    def _validate_scores(scores: Sequence[float], name: str) -> np.ndarray:
        arr = np.asarray(scores, dtype=float)
        if arr.ndim != 1 or arr.size == 0:
            raise ValueError(f"{name} must be a non-empty 1D sequence of finite floats")
        if not np.all(np.isfinite(arr)):
            raise ValueError(f"{name} contains NaN or infinite values")
        return arr

    def _build_bin_edges(self, baseline: np.ndarray) -> np.ndarray:
        if self.strategy == "quantile":
            quantiles = np.linspace(0.0, 1.0, self.n_bins + 1)
            edges = np.quantile(baseline, quantiles)
            # Deduplicate interior edges if baseline has repeated values
            unique_edges = np.unique(edges)
            if unique_edges.size >= 3:
                interior = unique_edges[1:-1]
                return np.concatenate(([-np.inf], interior, [np.inf]))

        # Uniform fallback over observed [min, max] (or [0, 1] if constant)
        lo = float(np.min(baseline))
        hi = float(np.max(baseline))
        if hi <= lo:
            lo, hi = 0.0, 1.0
        interior = np.linspace(lo, hi, self.n_bins + 1)[1:-1]
        return np.concatenate(([-np.inf], interior, [np.inf]))

    def _binned_proportions(self, arr: np.ndarray, edges: np.ndarray) -> np.ndarray:
        counts, _ = np.histogram(arr, bins=edges)
        props = counts.astype(float) / float(arr.size)
        # Smooth zero bins and renormalize so probabilities sum strictly to 1
        smoothed = np.maximum(props, self.epsilon)
        return smoothed / float(np.sum(smoothed))

    def fit(self, baseline_scores: Sequence[float]) -> PopulationStabilityMonitor:
        """Fit baseline bin edges and reference proportions."""
        arr = self._validate_scores(baseline_scores, "baseline_scores")
        edges = self._build_bin_edges(arr)
        self._bin_edges = edges
        self._baseline_props = self._binned_proportions(arr, edges)
        self._n_baseline = int(arr.size)
        return self

    def classify(self, psi: float) -> DriftStatus:
        """Map a scalar PSI value to its operational DriftStatus."""
        if psi >= self.critical_threshold:
            return DriftStatus.CRITICAL_DRIFT
        if psi >= self.warning_threshold:
            return DriftStatus.WARNING
        return DriftStatus.NOMINAL

    def compute_psi(
        self,
        live_scores: Sequence[float],
        baseline_scores: Sequence[float] | None = None,
    ) -> PSIReport:
        """Compute PSI between baseline and live risk score distributions."""
        live_arr = self._validate_scores(live_scores, "live_scores")

        if baseline_scores is not None:
            base_arr = self._validate_scores(baseline_scores, "baseline_scores")
            edges = self._build_bin_edges(base_arr)
            base_props = self._binned_proportions(base_arr, edges)
            n_base = int(base_arr.size)
        else:
            if self._bin_edges is None or self._baseline_props is None:
                raise ValueError(
                    "Monitor has no fitted baseline; call fit() or pass baseline_scores."
                )
            edges = self._bin_edges
            base_props = self._baseline_props
            n_base = self._n_baseline

        live_props = self._binned_proportions(live_arr, edges)
        psi_val = float(np.sum((live_props - base_props) * np.log(live_props / base_props)))
        psi_val = max(0.0, psi_val)

        return PSIReport(
            psi=psi_val,
            status=self.classify(psi_val),
            n_baseline=n_base,
            n_live=int(live_arr.size),
            bin_edges=tuple(float(e) for e in edges),
            baseline_proportions=tuple(float(p) for p in base_props),
            live_proportions=tuple(float(p) for p in live_props),
        )


@dataclass(frozen=True)
class ParityReport:
    """Snapshot of rolling bilingual false positive rate parity."""

    bangla_fpr: float
    latin_fpr: float
    parity_gap_pp: float
    abs_parity_gap_pp: float
    alert: bool
    bangla_negatives: int
    latin_negatives: int
    baseline_bangla_fpr: float
    baseline_latin_fpr: float
    baseline_gap_pp: float
    max_gap_pp: float


class BilingualParityTracker:
    """Rolling Bangla vs. Latin false positive rate parity monitor.

    Anchored to the verified v0.2.0 baseline:
      - Bangla FPR: 1.06% (0.0106)
      - Latin FPR: 1.43% (0.0143)
      - Baseline gap: -0.26 pp
      - Alert threshold: |Bangla FPR - Latin FPR| > 1.5 pp
    """

    def __init__(
        self,
        *,
        window_size: int = 1000,
        max_gap_pp: float = DEFAULT_MAX_PARITY_GAP_PP,
        baseline_bangla_fpr: float = V020_BASELINE_BANGLA_FPR,
        baseline_latin_fpr: float = V020_BASELINE_LATIN_FPR,
        baseline_gap_pp: float = V020_BASELINE_GAP_PP,
    ) -> None:
        if window_size < 1:
            raise ValueError(f"window_size must be >= 1, got {window_size}")
        if max_gap_pp <= 0.0:
            raise ValueError(f"max_gap_pp must be > 0, got {max_gap_pp}")

        self.window_size = int(window_size)
        self.max_gap_pp = float(max_gap_pp)
        self.baseline_bangla_fpr = float(baseline_bangla_fpr)
        self.baseline_latin_fpr = float(baseline_latin_fpr)
        self.baseline_gap_pp = float(baseline_gap_pp)

        self._windows: dict[str, deque[int]] = {
            "bangla": deque(maxlen=self.window_size),
            "latin": deque(maxlen=self.window_size),
        }

    def record(self, script: str, y_true: int, y_pred: int) -> bool:
        """Record a labeled decision; only true negatives (y_true == 0) update FPR.

        Returns True if the observation was a true negative added to the FPR window.
        """
        stratum = normalize_script(script)
        if y_true not in (0, 1):
            raise ValueError(f"y_true must be 0 or 1, got {y_true}")
        if y_pred not in (0, 1):
            raise ValueError(f"y_pred must be 0 or 1, got {y_pred}")
        if y_true == 0:
            self._windows[stratum].append(1 if y_pred == 1 else 0)
            return True
        return False

    def record_benign(self, script: str, false_positive: bool) -> None:
        """Directly record a benign (y_true == 0) outcome for the given script."""
        stratum = normalize_script(script)
        self._windows[stratum].append(1 if false_positive else 0)

    def update_batch(
        self,
        scripts: Sequence[str],
        y_true: Sequence[int],
        y_pred: Sequence[int],
    ) -> ParityReport:
        """Ingest a batch of labeled decisions and return the updated ParityReport."""
        if not (len(scripts) == len(y_true) == len(y_pred)):
            raise ValueError("scripts, y_true, and y_pred must have identical lengths")
        for sc, yt, yp in zip(scripts, y_true, y_pred):
            self.record(sc, int(yt), int(yp))
        return self.evaluate()

    def evaluate(self) -> ParityReport:
        """Compute rolling FPRs, parity gap in percentage points, and alert status."""
        bn_win = self._windows["bangla"]
        la_win = self._windows["latin"]

        bn_fpr = (
            float(sum(bn_win)) / float(len(bn_win))
            if len(bn_win) > 0
            else self.baseline_bangla_fpr
        )
        la_fpr = (
            float(sum(la_win)) / float(len(la_win))
            if len(la_win) > 0
            else self.baseline_latin_fpr
        )

        # When neither stratum has live observations yet, report verified v0.2.0 baseline gap
        if len(bn_win) == 0 and len(la_win) == 0:
            gap_pp = self.baseline_gap_pp
        else:
            gap_pp = (bn_fpr - la_fpr) * 100.0

        abs_gap_pp = abs(gap_pp)
        return ParityReport(
            bangla_fpr=bn_fpr,
            latin_fpr=la_fpr,
            parity_gap_pp=gap_pp,
            abs_parity_gap_pp=abs_gap_pp,
            alert=abs_gap_pp > self.max_gap_pp,
            bangla_negatives=len(bn_win),
            latin_negatives=len(la_win),
            baseline_bangla_fpr=self.baseline_bangla_fpr,
            baseline_latin_fpr=self.baseline_latin_fpr,
            baseline_gap_pp=self.baseline_gap_pp,
            max_gap_pp=self.max_gap_pp,
        )

    def reset(self) -> None:
        """Clear rolling windows for all script strata."""
        for win in self._windows.values():
            win.clear()


@dataclass(frozen=True)
class ACIUpdateResult:
    """Single-step Adaptive Conformal Inference (ACI) update record."""

    script: str
    step: int
    alpha_prev: float
    err_t: int
    alpha_next: float
    clipped: bool


class AdaptiveConformalUpdater:
    """Gibbs & Candes (2021) style Adaptive Conformal Inference (ACI) per script stratum.

    At each verified feedback step ``t`` for script stratum ``s``:
        ``alpha_{t+1} = clip(alpha_t + gamma * (alpha_target - err_t), alpha_min, alpha_max)``

    Designed to maintain long-run miscoverage near ``alpha_target`` (default 0.03)
    during 1,000/day flood surges without letting thresholds collapse or explode.
    """

    def __init__(
        self,
        *,
        alpha_target: float = 0.03,
        gamma: float = 0.005,
        alpha_min: float = ACI_ALPHA_MIN,
        alpha_max: float = ACI_ALPHA_MAX,
        initial_alpha: float | Mapping[str, float] | None = None,
    ) -> None:
        if not (0.0 < alpha_min < alpha_max < 1.0):
            raise ValueError(
                f"Expected 0 < alpha_min < alpha_max < 1, got ({alpha_min}, {alpha_max})"
            )
        if not (alpha_min <= alpha_target <= alpha_max):
            raise ValueError(
                f"alpha_target ({alpha_target}) must lie within [{alpha_min}, {alpha_max}]"
            )
        if gamma <= 0.0:
            raise ValueError(f"gamma must be > 0, got {gamma}")

        self.alpha_target = float(alpha_target)
        self.gamma = float(gamma)
        self.alpha_min = float(alpha_min)
        self.alpha_max = float(alpha_max)

        self._alphas: dict[str, float] = {}
        self._steps: dict[str, int] = {s: 0 for s in SUPPORTED_SCRIPTS}

        if initial_alpha is None:
            for s in SUPPORTED_SCRIPTS:
                self._alphas[s] = self.alpha_target
        elif isinstance(initial_alpha, Mapping):
            for s in SUPPORTED_SCRIPTS:
                val = float(initial_alpha.get(s, self.alpha_target))
                self._alphas[s] = self._clip(val)
        else:
            clipped = self._clip(float(initial_alpha))
            for s in SUPPORTED_SCRIPTS:
                self._alphas[s] = clipped

        self._initial_alphas: dict[str, float] = dict(self._alphas)

    def _clip(self, value: float) -> float:
        return max(self.alpha_min, min(self.alpha_max, float(value)))

    def get_alpha(self, script: str) -> float:
        """Return current adaptive alpha_t for the specified script stratum."""
        return self._alphas[normalize_script(script)]

    def get_all_alphas(self) -> dict[str, float]:
        """Return a copy of current alpha_t values across all script strata."""
        return dict(self._alphas)

    def get_step(self, script: str) -> int:
        """Return number of ACI updates applied to the specified script stratum."""
        return self._steps[normalize_script(script)]

    def update(self, script: str, err_t: int | bool) -> ACIUpdateResult:
        """Apply one Gibbs & Candes ACI step for the specified script stratum."""
        stratum = normalize_script(script)
        if isinstance(err_t, bool):
            err = 1 if err_t else 0
        elif err_t in (0, 1):
            err = int(err_t)
        else:
            raise ValueError(f"err_t must be 0, 1, or bool, got {err_t!r}")

        alpha_prev = self._alphas[stratum]
        raw_next = alpha_prev + self.gamma * (self.alpha_target - float(err))
        alpha_next = self._clip(raw_next)
        clipped = not math.isclose(raw_next, alpha_next, rel_tol=0.0, abs_tol=1e-12)

        self._alphas[stratum] = alpha_next
        self._steps[stratum] += 1

        return ACIUpdateResult(
            script=stratum,
            step=self._steps[stratum],
            alpha_prev=alpha_prev,
            err_t=err,
            alpha_next=alpha_next,
            clipped=clipped,
        )

    def update_batch(
        self,
        scripts: Sequence[str],
        errors: Sequence[int | bool],
    ) -> list[ACIUpdateResult]:
        """Apply sequential ACI updates across a batch of (script, err_t) observations."""
        if len(scripts) != len(errors):
            raise ValueError("scripts and errors must have identical lengths")
        return [self.update(sc, err) for sc, err in zip(scripts, errors)]

    def recalibrate_triage(
        self,
        triage: MondrianConformalTriage,
        scores: Sequence[float],
        labels: Sequence[int],
        scripts: Sequence[str],
    ) -> dict[str, tuple[float, float]]:
        """Recalibrate a MondrianConformalTriage instance using each stratum's current alpha_t."""
        arr_s = np.asarray(scores, dtype=float)
        arr_y = np.asarray(labels, dtype=int)
        norm_scripts = [normalize_script(sc) for sc in scripts]

        updated: dict[str, tuple[float, float]] = {}
        for stratum in SUPPORTED_SCRIPTS:
            idx = [i for i, sc in enumerate(norm_scripts) if sc == stratum]
            if not idx:
                updated[stratum] = triage.thresholds[stratum]
                continue
            sub_scores = arr_s[idx].tolist()
            sub_labels = arr_y[idx].tolist()
            sub_scripts = [stratum] * len(idx)
            triage.calibrate(
                sub_scores,
                sub_labels,
                sub_scripts,
                alpha=self._alphas[stratum],
            )
            updated[stratum] = triage.thresholds[stratum]
        return updated

    def reset(self, script: str | None = None) -> None:
        """Reset alpha_t and step counter for one stratum or all strata."""
        if script is not None:
            stratum = normalize_script(script)
            self._alphas[stratum] = self._initial_alphas[stratum]
            self._steps[stratum] = 0
        else:
            for s in SUPPORTED_SCRIPTS:
                self._alphas[s] = self._initial_alphas[s]
                self._steps[s] = 0


__all__ = [
    "ACI_ALPHA_MAX",
    "ACI_ALPHA_MIN",
    "DEFAULT_MAX_PARITY_GAP_PP",
    "PSI_CRITICAL_THRESHOLD",
    "PSI_WARNING_THRESHOLD",
    "SUPPORTED_SCRIPTS",
    "V020_BASELINE_BANGLA_FPR",
    "V020_BASELINE_GAP_PP",
    "V020_BASELINE_LATIN_FPR",
    "ACIUpdateResult",
    "AdaptiveConformalUpdater",
    "BilingualParityTracker",
    "DriftStatus",
    "PSIReport",
    "ParityReport",
    "PopulationStabilityMonitor",
    "normalize_script",
]
