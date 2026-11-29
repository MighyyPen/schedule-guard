"""Platt calibration, the F1 threshold rule and raw scores (evaluation protocol §4). Pure numpy.

The **raw score** is the model's output in log-odds. XGBoost's margin is exactly what TreeSHAP
explains (ADR 0005); other models use the logit of their predicted probability. Platt scaling
maps raw scores to calibrated probabilities: ``p = sigmoid(a * score + b)``.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from sklearn.base import ClassifierMixin
from sklearn.linear_model import LogisticRegression

EPS = 1e-6


def raw_score(model: ClassifierMixin, X: np.ndarray) -> np.ndarray:
    """Model output in log-odds."""
    if hasattr(model, "get_booster"):  # XGBoost: the margin TreeSHAP explains
        return np.asarray(model.predict(X, output_margin=True), dtype=float)
    p = np.clip(model.predict_proba(X)[:, 1], EPS, 1 - EPS)
    return np.log(p / (1 - p))


def sigmoid(z: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-z))


@dataclass(frozen=True)
class Platt:
    """``p = sigmoid(a * score + b)``. ``a = 0`` means a constant score (prevalence)."""

    a: float
    b: float

    def __call__(self, score: np.ndarray) -> np.ndarray:
        return sigmoid(self.a * np.asarray(score, dtype=float) + self.b)


def fit_platt(score: np.ndarray, y: np.ndarray) -> Platt:
    """Fit Platt scaling on (score, label) pairs.

    A constant score cannot be scaled, so it maps to the observed prevalence.
    """
    score, y = np.asarray(score, dtype=float), np.asarray(y, dtype=int)
    if np.ptp(score) == 0:
        p = float(np.clip(y.mean(), EPS, 1 - EPS))
        return Platt(0.0, float(np.log(p / (1 - p))))
    lr = LogisticRegression(C=1e6, max_iter=1000).fit(score.reshape(-1, 1), y)
    return Platt(float(lr.coef_[0, 0]), float(lr.intercept_[0]))


def f1_threshold(prob: np.ndarray, y: np.ndarray) -> tuple[float, float]:
    """``(threshold, f1)``: the threshold that maximises F1 when ``predicted = prob >= t``.

    Candidates are the distinct predicted values; ties resolve to the highest threshold.
    """
    prob, y = np.asarray(prob, dtype=float), np.asarray(y, dtype=int)
    best_t, best_f1 = float(prob.max()), -1.0
    pos = y.sum()
    for t in np.unique(prob)[::-1]:
        pred = prob >= t
        tp = int((pred & (y == 1)).sum())
        denom = pred.sum() + pos
        f1 = 2 * tp / denom if denom else 0.0
        if f1 > best_f1:
            best_t, best_f1 = float(t), f1
    return best_t, best_f1
