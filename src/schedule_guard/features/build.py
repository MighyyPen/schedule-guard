"""Build the feature table: one row per snapshot, one column per registered feature.

Pure apart from :func:`load_project`, which reads one project's records from MongoDB.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

import pandas as pd
from pymongo.database import Database

from schedule_guard.features.context import FIELDS, ProjectContext, Snapshot, build_context
from schedule_guard.features.issue_activity import issue_activity
from schedule_guard.features.issue_attributes import issue_attributes
from schedule_guard.features.people import people
from schedule_guard.features.project_context import project_context
from schedule_guard.features.registry import FEATURE_NAMES
from schedule_guard.features.release_scope import release_scope

GROUPS = (issue_attributes, issue_activity, release_scope, project_context, people)


def features_for(ctx: ProjectContext, snap: Snapshot) -> dict[str, float]:
    """All registered features for one snapshot."""
    s = snap.time
    row: dict[str, float] = {}
    for group in GROUPS:
        row.update(group(ctx, snap, s))
    for name in FEATURE_NAMES:
        if name.startswith("project_") and name[len("project_") :].isupper():
            row[name] = float(name == f"project_{ctx.project}")
    missing = set(FEATURE_NAMES) - set(row)
    extra = set(row) - set(FEATURE_NAMES)
    if missing or extra:
        raise KeyError(f"unregistered or missing features: extra={extra} missing={missing}")
    return {n: row[n] for n in FEATURE_NAMES}


def build_features(ctx: ProjectContext, snapshots: Sequence[Snapshot]) -> pd.DataFrame:
    """Feature table indexed by ``issue_id``, columns in ``FEATURE_NAMES`` order."""
    rows = [features_for(ctx, snap) for snap in snapshots]
    return pd.DataFrame(rows, index=pd.Index([s.issue_id for s in snapshots], name="issue_id"),
                        columns=list(FEATURE_NAMES))  # fmt: skip


def snapshots_from_labels(labels: Iterable[dict]) -> list[Snapshot]:
    """Snapshot option A (ADR 0005): at ``deadline_set_at``, committed to the first fix versions."""
    return [
        Snapshot(lab["issue_id"], lab["deadline_set_at"], tuple(lab["first_fix_version_ids"]))
        for lab in labels
    ]


def load_project(db: Database, project: str) -> tuple[ProjectContext, list[dict]]:
    """Read one project's clean records and labels; return its context and its labels."""
    issues = list(db.issues.find({"project": project}, {
        "issue_id": 1, "created": 1, "resolved": 1, "issue_type": 1, "priority": 1,
        "assignee_id": 1, "reporter_id": 1, "creator_id": 1, "time_original_estimate_s": 1,
        "summary_length": 1, "description_length": 1, "components": 1, "labels": 1,
        "affects_version_ids": 1, "fix_version_ids": 1,
    }))  # fmt: skip
    changes = db.issue_changes.find({"project": project}, {
        "_id": 0, "issue_id": 1, "at": 1, "history_id": 1, "seq": 1, "author_id": 1,
        "field": 1, "from": 1, "to": 1, "from_string": 1, "to_string": 1,
        "from_length": 1, "to_length": 1,
    })  # fmt: skip
    slim = (c if c["field"] in FIELDS else {k: c[k] for k in ("issue_id", "at", "author_id",
            "field")} for c in changes)  # fmt: skip
    comments = db.comments.find({"project": project}, {"_id": 0, "issue_id": 1, "created": 1,
                                                       "author_id": 1})  # fmt: skip
    labels = list(db.labels.find({"project": project}))
    return build_context(project, issues, slim, comments, labels), labels
