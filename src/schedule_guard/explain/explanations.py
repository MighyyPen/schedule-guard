"""Build, store and recompute explanations (field contract, ADR 0005; stage 6).

Every test-period prediction of a current XGBoost model gets an ``explanations`` document with
the same ``_id``. Each document holds the base value, the model margin, the additivity error,
all 36 contributions ranked by |SHAP|, and up to 5 template statements. ``feature_importance``
holds mean |SHAP| over those test explanations.

:func:`recompute` rebuilds one explanation from the stored model file and features.
``tests/explain/`` checks that it equals the stored one.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from pymongo.database import Database
from xgboost import XGBClassifier

from schedule_guard.explain.shap_values import ShapResult, tree_shap
from schedule_guard.explain.template import TEMPLATE_VERSION, statements
from schedule_guard.features.registry import FEATURE_NAMES

BATCH = 2_000


def contributions(x: np.ndarray, shap_row: np.ndarray) -> list[dict[str, Any]]:
    """All features' values and SHAP values, ranked by |SHAP| (1 = largest; ties by name)."""
    order = sorted(range(len(FEATURE_NAMES)), key=lambda j: (-abs(shap_row[j]), FEATURE_NAMES[j]))
    out = []
    for rank, j in enumerate(order, 1):
        v = float(x[j])
        out.append(
            {
                "feature": FEATURE_NAMES[j],
                "value": None if math.isnan(v) else v,
                "shap": float(shap_row[j]),
                "rank": rank,
            }
        )
    return out


def explanation_docs(
    predictions: Sequence[dict], X: np.ndarray, res: ShapResult, created_at: datetime | None
) -> list[dict[str, Any]]:
    """``explanations`` documents for ``predictions`` (rows of ``X`` in the same order)."""
    docs = []
    err = res.additivity_error
    for i, p in enumerate(predictions):
        contrib = contributions(X[i], res.values[i])
        doc = {
            "_id": p["_id"],
            "issue_id": p["issue_id"],
            "display_id": p["display_id"],
            "model_version": p["model_version"],
            "tolerance_days": p["tolerance_days"],
            "snapshot_time": p["snapshot_time"],
            "base_value": res.base_value,
            "model_output": float(res.margin[i]),
            "additivity_error": float(err[i]),
            "contributions": contrib,
            "statements": statements(contrib),
            "template_version": TEMPLATE_VERSION,
        }
        if created_at is not None:
            doc["created_at"] = created_at
        docs.append(doc)
    return docs


def importance_docs(model_version: str, tolerance: int, res: ShapResult) -> list[dict]:
    """``feature_importance`` documents: mean |SHAP| per feature over the explained rows."""
    mean_abs = np.abs(res.values).mean(axis=0)
    order = sorted(range(len(FEATURE_NAMES)), key=lambda j: (-mean_abs[j], FEATURE_NAMES[j]))
    return [
        {
            "_id": f"{model_version}|{tolerance}|{FEATURE_NAMES[j]}",
            "model_version": model_version,
            "tolerance_days": int(tolerance),
            "feature": FEATURE_NAMES[j],
            "mean_abs_shap": float(mean_abs[j]),
            "rank": r,
            "n_predictions": int(res.values.shape[0]),
        }
        for r, j in enumerate(order, 1)
    ]


def load_xgb(path: str) -> XGBClassifier:
    """Load a stored XGBoost model file."""
    model = XGBClassifier()
    model.load_model(path)
    return model


def explain_model(
    db: Database, model_doc: dict, table: pd.DataFrame, created_at: datetime
) -> dict[str, Any]:
    """Explain every test prediction of one XGBoost model; store and return a summary."""
    v, t = model_doc["model_version"], model_doc["tolerance_days"]
    preds = list(
        db.predictions.find({"model_version": v, "tolerance_days": t, "split": "test"}).sort(
            "_id", 1
        )
    )
    X = table.loc[[p["issue_id"] for p in preds], list(FEATURE_NAMES)].to_numpy(dtype=float)
    res = tree_shap(load_xgb(model_doc["artifact_path"]), X)
    docs = explanation_docs(preds, X, res, created_at)
    db.explanations.delete_many({"model_version": v, "tolerance_days": t})
    for i in range(0, len(docs), BATCH):
        db.explanations.insert_many(docs[i : i + BATCH])
    db.feature_importance.delete_many({"model_version": v, "tolerance_days": t})
    db.feature_importance.insert_many(importance_docs(v, t, res))
    err = res.additivity_error
    return {
        "model_version": v,
        "tolerance_days": t,
        "explanations": len(docs),
        "max_additivity_error": float(err.max()),
        "over_1e-6": int((err > 1e-6).sum()),
        "over_1e-5": int((err > 1e-5).sum()),
    }


def recompute(db: Database, issue_id: str, model_version: str, data_dir: Path) -> dict[str, Any]:
    """Rebuild one explanation from the stored model file and the feature table.

    The result equals the stored document apart from ``created_at``, which is omitted.
    """
    pred = db.predictions.find_one({"issue_id": issue_id, "model_version": model_version})
    if pred is None:
        raise KeyError(f"no prediction for {issue_id} under {model_version}")
    model_doc = db.models.find_one({"_id": model_version})
    table = pd.read_parquet(data_dir / "interim" / "features.parquet")
    X = table.loc[[issue_id], list(FEATURE_NAMES)].to_numpy(dtype=float)
    res = tree_shap(load_xgb(model_doc["artifact_path"]), X)
    return explanation_docs([pred], X, res, created_at=None)[0]
