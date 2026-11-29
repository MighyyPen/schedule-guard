"""Model constructors (evaluation protocol §3). Default parameters here; tuning is stage 5.

Class imbalance is handled with class weights, never by resampling. Every source of randomness
is seeded from ``config.RANDOM_SEED``.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
from sklearn.base import ClassifierMixin
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

from schedule_guard.config import RANDOM_SEED

MODEL_TYPES = ("xgboost", "logistic_regression", "random_forest", "prevalence")


def _pos_weight(y: np.ndarray) -> float:
    pos = float(np.sum(y))
    return (len(y) - pos) / pos if pos else 1.0


def default_model(model_type: str, y_train: np.ndarray, n_jobs: int = 4) -> ClassifierMixin:
    """An unfitted model of ``model_type`` with default parameters and class weighting."""
    makers: dict[str, Callable[[], ClassifierMixin]] = {
        "xgboost": lambda: XGBClassifier(
            random_state=RANDOM_SEED,
            n_jobs=n_jobs,
            scale_pos_weight=_pos_weight(y_train),
            eval_metric="aucpr",
            tree_method="hist",
        ),  # fmt: skip
        "logistic_regression": lambda: make_pipeline(
            SimpleImputer(strategy="median", add_indicator=True, keep_empty_features=True),
            StandardScaler(),
            LogisticRegression(max_iter=2000, class_weight="balanced", random_state=RANDOM_SEED),
        ),
        "random_forest": lambda: make_pipeline(
            SimpleImputer(strategy="median", add_indicator=True, keep_empty_features=True),
            RandomForestClassifier(
                random_state=RANDOM_SEED, n_jobs=n_jobs, class_weight="balanced"
            ),  # fmt: skip
        ),
        "prevalence": lambda: DummyClassifier(strategy="prior"),
    }
    if model_type not in makers:
        raise ValueError(f"unknown model type {model_type!r}; expected one of {MODEL_TYPES}")
    return makers[model_type]()
