"""Stage ``features``: build the modelling table (features + labels) and save it.

One row per labelled issue at its commitment snapshot. Saved to
``$DATA_DIR/interim/features.parquet`` (gitignored); a summary goes to ``reports/stage4_features/``.
"""

from __future__ import annotations

import gc
from pathlib import Path

import pandas as pd
from pymongo.database import Database

from schedule_guard.config import LATE_TOLERANCE_DAYS, SELECTED_PROJECTS
from schedule_guard.features.build import build_features, load_project, snapshots_from_labels
from schedule_guard.features.registry import FEATURE_NAMES

LABEL_COLUMNS = ["project", "snapshot_time", "resolved", "deadline", "days_late"] + [
    f"late_{t}d" for t in LATE_TOLERANCE_DAYS
]


def build_table(db: Database) -> pd.DataFrame:
    """Features and labels for every selected project, indexed by ``issue_id``."""
    parts = []
    gc.disable()
    try:
        for _, project in SELECTED_PROJECTS:
            ctx, labels = load_project(db, project)
            X = build_features(ctx, snapshots_from_labels(labels))
            y = (
                pd.DataFrame(labels)
                .set_index("issue_id")
                .rename(columns={"deadline_set_at": "snapshot_time"})
            )
            parts.append(X.join(y[LABEL_COLUMNS], how="inner"))
            del ctx
    finally:
        gc.enable()
    table = pd.concat(parts).sort_values("snapshot_time", kind="stable")
    assert list(table.columns[: len(FEATURE_NAMES)]) == list(FEATURE_NAMES)
    return table


def save_table(table: pd.DataFrame, data_dir: Path) -> Path:
    """Write the table to ``<data_dir>/interim/features.parquet``."""
    path = data_dir / "interim" / "features.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    table.to_parquet(path)
    return path


def feature_summary(table: pd.DataFrame) -> pd.DataFrame:
    """Per feature and project: mean, median, share missing and share zero."""
    rows = []
    for project, g in table.groupby("project"):
        for f in FEATURE_NAMES:
            col = g[f]
            rows.append({
                "project": project, "feature": f, "mean": round(col.mean(), 4),
                "median": round(col.median(), 4), "missing_share": round(col.isna().mean(), 4),
                "zero_share": round((col == 0).mean(), 4),
            })  # fmt: skip
    return pd.DataFrame(rows)
