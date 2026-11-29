"""Read-only queries behind the Streamlit app's three views (CLAUDE.md §8).

Every function only reads. The app connects as the ``read``-only user, so MongoDB refuses any
write anyway (``db/app_user.py``). Views identify issues by the anonymised ``display_id``,
never by Jira key or id. Only test-period predictions of the current XGBoost model are shown:
those are the ones with explanations (stage 6).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pymongo import ASCENDING, DESCENDING
from pymongo.database import Database

MODEL_TYPE = "xgboost"
SPLIT = "test"
PAGE_SIZE = 50


@dataclass(frozen=True)
class RiskPage:
    """One page of the risk list."""

    rows: list[dict[str, Any]]
    total: int
    page: int
    page_size: int

    @property
    def n_pages(self) -> int:
        return max(1, -(-self.total // self.page_size))


def current_model(db: Database, tolerance: int) -> dict[str, Any] | None:
    """The current XGBoost model document for a tolerance, or None."""
    return db.models.find_one(
        {"model_type": MODEL_TYPE, "tolerance_days": tolerance, "current": True}
    )


def tolerances(db: Database) -> list[int]:
    """Tolerances that have a current XGBoost model, ascending."""
    return sorted(db.models.distinct("tolerance_days", {"model_type": MODEL_TYPE, "current": True}))


def projects(db: Database, model_version: str) -> list[str]:
    """Projects present in the model's test predictions, sorted."""
    return sorted(
        db.predictions.distinct("project", {"model_version": model_version, "split": SPLIT})
    )


def risk_page(
    db: Database,
    model_version: str,
    tolerance: int,
    project: str | None = None,
    page: int = 0,
    page_size: int = PAGE_SIZE,
) -> RiskPage:
    """Test-period predictions ordered by calibrated risk (highest first; ties by ``_id``)."""
    q: dict[str, Any] = {
        "model_version": model_version,
        "tolerance_days": tolerance,
        "split": SPLIT,
    }
    if project:
        q["project"] = project
    total = db.predictions.count_documents(q)
    page = min(max(page, 0), max(0, -(-total // page_size) - 1))
    proj = {
        "_id": 1,
        "display_id": 1,
        "project": 1,
        "probability_late": 1,
        "predicted_late": 1,
        "threshold": 1,
        "snapshot_time": 1,
    }
    cur = (
        db.predictions.find(q, proj)
        .sort([("probability_late", DESCENDING), ("_id", ASCENDING)])
        .skip(page * page_size)
        .limit(page_size)
    )
    return RiskPage(list(cur), total, page, page_size)


def issue(
    db: Database, display_id: str, model_version: str, tolerance: int
) -> tuple[dict[str, Any], dict[str, Any]] | None:
    """``(prediction, explanation)`` for one display id under a model, or None."""
    pred = db.predictions.find_one(
        {
            "display_id": display_id,
            "model_version": model_version,
            "tolerance_days": tolerance,
            "split": SPLIT,
        }
    )
    if pred is None:
        return None
    expl = db.explanations.find_one({"_id": pred["_id"]})
    return (pred, expl) if expl is not None else None


def importance(db: Database, model_version: str, tolerance: int) -> list[dict[str, Any]]:
    """Global feature importance (mean |SHAP| over test predictions), by rank."""
    return list(
        db.feature_importance.find(
            {"model_version": model_version, "tolerance_days": tolerance}, {"_id": 0}
        ).sort("rank", ASCENDING)
    )
