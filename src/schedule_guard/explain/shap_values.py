"""TreeSHAP for the XGBoost models, with the additivity check (protocol §8, ADR 0006).

SHAP values explain the model's **raw output in log-odds** (its margin), not the calibrated
probability (ADR 0005). ``shap.TreeExplainer`` gives exact TreeSHAP; on these models its values
are identical to XGBoost's own ``pred_contribs`` (``tests/explain/``).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import shap
from xgboost import XGBClassifier

#: ``|base + sum(shap) - margin|`` must not exceed this (ADR 0006: 32-bit arithmetic).
ADDITIVITY_TOLERANCE = 1e-5
#: The original protocol tolerance, still reported alongside (ADR 0006).
ORIGINAL_TOLERANCE = 1e-6


@dataclass(frozen=True)
class ShapResult:
    """TreeSHAP output for a batch of rows."""

    base_value: float
    values: np.ndarray  # (n_rows, n_features), log-odds
    margin: np.ndarray  # the model's raw output per row, log-odds

    @property
    def additivity_error(self) -> np.ndarray:
        """``|base + sum(shap) - margin|`` per row."""
        return np.abs(self.base_value + self.values.sum(axis=1) - self.margin)


def tree_shap(model: XGBClassifier, X: np.ndarray) -> ShapResult:
    """Exact TreeSHAP values and the model margin for ``X`` (NaN = missing)."""
    explainer = shap.TreeExplainer(model)
    values = np.asarray(explainer.shap_values(X), dtype=float)
    base = float(np.ravel(explainer.expected_value)[0])
    margin = np.asarray(model.predict(X, output_margin=True), dtype=float)
    return ShapResult(base, values, margin)
