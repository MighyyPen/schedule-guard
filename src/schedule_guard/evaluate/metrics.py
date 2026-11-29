"""Metrics, bootstrap confidence intervals and paired comparisons (evaluation protocol §4–§5).

Pure numpy and scikit-learn. All bootstraps draw the same resampled row indices
(``bootstrap_indices``), seeded from ``config.RANDOM_SEED``, so comparisons between models are
paired: every model is scored on exactly the same resamples.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping

import numpy as np
from sklearn.metrics import average_precision_score, roc_auc_score

from schedule_guard.config import RANDOM_SEED

N_BOOTSTRAP = 2_000
CI_LEVEL = 0.95
ECE_BINS = 10


def _confusion(y: np.ndarray, pred: np.ndarray) -> tuple[int, int, int, int]:
    y, pred = y.astype(bool), pred.astype(bool)
    tp = int((y & pred).sum())
    fp = int((~y & pred).sum())
    fn = int((y & ~pred).sum())
    tn = int((~y & ~pred).sum())
    return tp, fp, fn, tn


def precision(y: np.ndarray, pred: np.ndarray) -> float:
    tp, fp, _, _ = _confusion(y, pred)
    return tp / (tp + fp) if tp + fp else 0.0


def recall(y: np.ndarray, pred: np.ndarray) -> float:
    tp, _, fn, _ = _confusion(y, pred)
    return tp / (tp + fn) if tp + fn else 0.0


def f1(y: np.ndarray, pred: np.ndarray) -> float:
    tp, fp, fn, _ = _confusion(y, pred)
    return 2 * tp / (2 * tp + fp + fn) if tp else 0.0


def mcc(y: np.ndarray, pred: np.ndarray) -> float:
    """Matthews correlation coefficient; 0 when it is undefined (a constant prediction)."""
    tp, fp, fn, tn = _confusion(y, pred)
    denom = np.sqrt(float(tp + fp) * (tp + fn) * (tn + fp) * (tn + fn))
    return float((tp * tn - fp * fn) / denom) if denom else 0.0


def auc_pr(y: np.ndarray, p: np.ndarray) -> float:
    """Average precision (the protocol's primary metric)."""
    return float(average_precision_score(y, p))


def roc_auc(y: np.ndarray, p: np.ndarray) -> float:
    """ROC-AUC; 0.5 for a constant score."""
    return float(roc_auc_score(y, p)) if np.ptp(p) > 0 else 0.5


def brier(y: np.ndarray, p: np.ndarray) -> float:
    return float(np.mean((np.asarray(p, float) - np.asarray(y, float)) ** 2))


def ece(y: np.ndarray, p: np.ndarray, bins: int = ECE_BINS) -> float:
    """Expected calibration error: equal-width bins, weighted mean |mean predicted − observed|.

    ECE is biased upward under bootstrap resampling, because sampling noise widens each bin's
    gap. Its percentile interval can therefore lie above the point estimate.
    """
    y, p = np.asarray(y, float), np.asarray(p, float)
    idx = np.minimum((p * bins).astype(int), bins - 1)
    total = 0.0
    for b in range(bins):
        m = idx == b
        if m.any():
            total += m.mean() * abs(p[m].mean() - y[m].mean())
    return float(total)


def reliability(y: np.ndarray, p: np.ndarray, bins: int = ECE_BINS) -> list[dict]:
    """Reliability-diagram rows: per equal-width bin, n, mean predicted and observed rate."""
    y, p = np.asarray(y, float), np.asarray(p, float)
    idx = np.minimum((p * bins).astype(int), bins - 1)
    out = []
    for b in range(bins):
        m = idx == b
        if m.any():
            out.append(
                {
                    "bin": b,
                    "bin_low": b / bins,
                    "bin_high": (b + 1) / bins,
                    "n": int(m.sum()),
                    "mean_predicted": float(p[m].mean()),
                    "observed_rate": float(y[m].mean()),
                }
            )
    return out


SCORE_METRICS: dict[str, Callable[[np.ndarray, np.ndarray], float]] = {
    "auc_pr": auc_pr,
    "roc_auc": roc_auc,
    "brier": brier,
    "ece": ece,
}
DECISION_METRICS: dict[str, Callable[[np.ndarray, np.ndarray], float]] = {
    "precision": precision,
    "recall": recall,
    "f1": f1,
    "mcc": mcc,
}
METRICS = (*SCORE_METRICS, *DECISION_METRICS)


def point(y: np.ndarray, p: np.ndarray, pred: np.ndarray) -> dict[str, float]:
    """Every protocol metric on one sample."""
    out = {k: f(y, p) for k, f in SCORE_METRICS.items()}
    out.update({k: f(y, pred) for k, f in DECISION_METRICS.items()})
    return out


def bootstrap_indices(n: int, b: int = N_BOOTSTRAP, seed: int = RANDOM_SEED) -> np.ndarray:
    """``(b, n)`` resampled row indices (with replacement), the same for every model."""
    return np.random.default_rng(seed).integers(0, n, size=(b, n))


def _ci(samples: np.ndarray, level: float = CI_LEVEL) -> tuple[float, float]:
    lo, hi = np.percentile(samples, [100 * (1 - level) / 2, 100 * (1 + level) / 2])
    return float(lo), float(hi)


def with_ci(
    y: np.ndarray, p: np.ndarray, pred: np.ndarray, idx: np.ndarray
) -> dict[str, dict[str, float]]:
    """Point estimate and percentile 95% CI for every metric, over the resamples ``idx``.

    A resample with only one class leaves AUC-PR and ROC-AUC undefined; it is skipped for those
    metrics, and ``n_resamples`` reports how many were used.
    """
    y, p, pred = np.asarray(y), np.asarray(p, float), np.asarray(pred, bool)
    est = point(y, p, pred)
    samples: dict[str, list[float]] = {k: [] for k in METRICS}
    for r in idx:
        yr = y[r]
        two_classes = 0 < yr.sum() < len(yr)
        for k, f in SCORE_METRICS.items():
            if k in ("auc_pr", "roc_auc") and not two_classes:
                continue
            samples[k].append(f(yr, p[r]))
        for k, f in DECISION_METRICS.items():
            samples[k].append(f(yr, pred[r]))
    out = {}
    for k in METRICS:
        lo, hi = _ci(np.array(samples[k]))
        out[k] = {"estimate": est[k], "ci_low": lo, "ci_high": hi, "n_resamples": len(samples[k])}
    return out


def paired_difference(
    y: np.ndarray,
    p_a: np.ndarray,
    p_b: np.ndarray,
    idx: np.ndarray,
    metric: Callable[[np.ndarray, np.ndarray], float] = auc_pr,
) -> dict[str, float]:
    """Paired bootstrap of ``metric(a) − metric(b)`` on the same resamples (protocol §5).

    ``a_better`` is True only if the whole 95% CI of the difference lies above 0.
    """
    y = np.asarray(y)
    diffs = []
    for r in idx:
        yr = y[r]
        if 0 < yr.sum() < len(yr):
            diffs.append(metric(yr, p_a[r]) - metric(yr, p_b[r]))
    lo, hi = _ci(np.array(diffs))
    return {
        "estimate": metric(y, p_a) - metric(y, p_b),
        "ci_low": lo,
        "ci_high": hi,
        "n_resamples": len(diffs),
        "a_better": lo > 0,
        "b_better": hi < 0,
    }


def summarise(results: Mapping[str, dict[str, float]]) -> dict[str, float]:
    """Flatten ``with_ci`` output into one row: ``<metric>``, ``<metric>_ci_low`` …"""
    row = {}
    for k, v in results.items():
        row[k] = v["estimate"]
        row[f"{k}_ci_low"] = v["ci_low"]
        row[f"{k}_ci_high"] = v["ci_high"]
    return row
