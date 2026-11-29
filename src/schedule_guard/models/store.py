"""Stage 5 storage: model metadata, model files and predictions (I/O at the edge).

Model files go to ``$DATA_DIR/models/`` (gitignored): XGBoost as JSON, the others with joblib.
``models`` documents record everything needed to trace a prediction back to its model. A run
marks its models ``current`` and clears the flag on older versions of the same type and
tolerance, which stay stored (outputs are versioned, CLAUDE.md §5.8).
"""

from __future__ import annotations

import subprocess
from datetime import UTC, datetime
from pathlib import Path

import joblib
import pandas as pd
from pymongo.database import Database

from schedule_guard.features.registry import FEATURE_NAMES
from schedule_guard.labels.late import LABEL_VERSION
from schedule_guard.models.train import TrainedModel, prediction_records

BATCH = 5_000


def git_commit() -> str:
    """Short hash of the current commit (``unknown`` outside a git checkout)."""
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=True
        )
        return out.stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


class DisplayIdCollision(ValueError):
    """Two issues would be shown under the same anonymised id (ADR 0007)."""


def check_unique_display_ids(records: list[dict]) -> None:
    """Raise if two different issues share a ``display_id`` among ``records``."""
    seen: dict[str, str] = {}
    for r in records:
        other = seen.setdefault(r["display_id"], r["issue_id"])
        if other != r["issue_id"]:
            raise DisplayIdCollision(f"display id {r['display_id']} used by two issues")


def save_model_file(tm: TrainedModel, model_dir: Path) -> Path:
    """Write the fitted model to disk and return its path."""
    model_dir.mkdir(parents=True, exist_ok=True)
    if tm.model_type == "xgboost":
        path = model_dir / f"{tm.model_version}.json"
        tm.model.save_model(path)
    else:
        path = model_dir / f"{tm.model_version}.joblib"
        joblib.dump(tm.model, path)
    return path


def store(
    db: Database,
    models: list[TrainedModel],
    table: pd.DataFrame,
    cutoff: pd.Timestamp,
    model_dir: Path,
) -> dict[str, int]:
    """Store model files, ``models`` metadata and ``predictions``; return counts per version."""
    now = datetime.now(UTC)
    commit = git_commit()
    counts = {}
    for tm in models:
        path = save_model_file(tm, model_dir)
        db.models.update_many(
            {"model_type": tm.model_type, "tolerance_days": tm.tolerance_days},
            {"$set": {"current": False}},
        )
        db.models.replace_one(
            {"_id": tm.model_version},
            {
                "_id": tm.model_version,
                "model_version": tm.model_version,
                "model_type": tm.model_type,
                "tolerance_days": int(tm.tolerance_days),
                "current": True,
                "params": tm.params,
                "config_index": int(tm.config_index),
                "cv_auc_pr": [float(v) for v in tm.cv_auc_pr],
                "cv_auc_pr_mean": float(tm.cv_auc_pr_mean),
                "platt_a": float(tm.platt.a),
                "platt_b": float(tm.platt.b),
                "threshold": float(tm.threshold),
                "oof_f1": float(tm.oof_f1),
                "n_train_final": int(tm.n_train_final),
                "features": list(FEATURE_NAMES),
                "label_version": LABEL_VERSION,
                "test_cutoff": cutoff.to_pydatetime(),
                "artifact_path": str(path),
                "git_commit": commit,
                "created_at": now,
            },
            upsert=True,
        )
        recs = prediction_records(tm, table, cutoff, now)
        check_unique_display_ids(recs)
        db.predictions.delete_many(
            {"model_version": tm.model_version, "tolerance_days": tm.tolerance_days}
        )
        for i in range(0, len(recs), BATCH):
            db.predictions.insert_many(recs[i : i + BATCH])
        counts[tm.model_version] = len(recs)
    return counts
