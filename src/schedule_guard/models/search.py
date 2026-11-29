"""Hyperparameter search spaces and tuned model constructors (evaluation protocol §3).

The spaces were fixed in code, and committed, before any tuning run. Every configuration is
sampled from a generator seeded by ``config.RANDOM_SEED``. The same configurations are tried at
each tolerance, so tolerances are compared on equal terms.
"""

from __future__ import annotations

from typing import Any

import numpy as np
from sklearn.base import ClassifierMixin
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

from schedule_guard.config import RANDOM_SEED
from schedule_guard.models.factory import _pos_weight, default_model

N_CONFIGS = 50
TUNED_TYPES = ("xgboost", "logistic_regression", "random_forest")


def _log_uniform(rng: np.random.Generator, lo: float, hi: float) -> float:
    return float(np.exp(rng.uniform(np.log(lo), np.log(hi))))


def _sample(model_type: str, rng: np.random.Generator) -> dict[str, Any]:
    if model_type == "xgboost":
        return {
            "n_estimators": int(rng.integers(100, 801)),
            "max_depth": int(rng.integers(2, 9)),
            "learning_rate": _log_uniform(rng, 0.01, 0.3),
            "subsample": float(rng.uniform(0.6, 1.0)),
            "colsample_bytree": float(rng.uniform(0.5, 1.0)),
            "min_child_weight": float(rng.integers(1, 21)),
            "reg_lambda": _log_uniform(rng, 0.1, 10.0),
            "gamma": float(rng.uniform(0.0, 5.0)),
        }
    if model_type == "logistic_regression":
        return {"C": _log_uniform(rng, 1e-3, 1e2)}
    if model_type == "random_forest":
        depths = [None, 4, 6, 8, 12, 16, 20]
        return {
            "n_estimators": int(rng.choice([100, 200, 300, 500])),
            "max_depth": depths[int(rng.integers(0, len(depths)))],
            "min_samples_leaf": int(rng.integers(1, 51)),
            "max_features": [("sqrt"), 0.3, 0.5, 0.8][int(rng.integers(0, 4))],
        }
    raise ValueError(f"no search space for {model_type!r}")


def sample_configs(model_type: str, n: int = N_CONFIGS) -> list[dict[str, Any]]:
    """``n`` configurations for ``model_type``, deterministic for a given seed and type."""
    seed = RANDOM_SEED + TUNED_TYPES.index(model_type)
    rng = np.random.default_rng(seed)
    return [_sample(model_type, rng) for _ in range(n)]


def build_model(
    model_type: str, params: dict[str, Any] | None, y_train: np.ndarray, n_jobs: int = 4
) -> ClassifierMixin:
    """An unfitted model; ``params=None`` gives the default model (the prevalence baseline
    has no parameters)."""
    if params is None or model_type == "prevalence":
        return default_model(model_type, y_train, n_jobs)
    if model_type == "xgboost":
        return XGBClassifier(
            **params,
            random_state=RANDOM_SEED,
            n_jobs=n_jobs,
            scale_pos_weight=_pos_weight(y_train),
            eval_metric="aucpr",
            tree_method="hist",
        )
    imputer = SimpleImputer(strategy="median", add_indicator=True, keep_empty_features=True)
    if model_type == "logistic_regression":
        return make_pipeline(
            imputer,
            StandardScaler(),
            LogisticRegression(
                **params, max_iter=2000, class_weight="balanced", random_state=RANDOM_SEED
            ),
        )
    if model_type == "random_forest":
        return make_pipeline(
            imputer,
            RandomForestClassifier(
                **params, random_state=RANDOM_SEED, n_jobs=n_jobs, class_weight="balanced"
            ),
        )
    raise ValueError(f"unknown model type {model_type!r}")
