"""MongoDB collections: JSON Schema validators, indexes and an idempotent setup function.

Every collection is created with a ``$jsonSchema`` validator (strict level, error action), so a
record with a missing field or a wrong type is rejected at write time. Documented in
``docs/data_model.md``; keep the two in step.
"""

from __future__ import annotations

from typing import Any

from pymongo import ASCENDING, IndexModel
from pymongo.database import Database

STR = {"bsonType": "string"}
STR_N = {"bsonType": ["string", "null"]}
DATE = {"bsonType": "date"}
DATE_N = {"bsonType": ["date", "null"]}
INT = {"bsonType": "int"}
INT_N = {"bsonType": ["int", "long", "null"]}
DBL_N = {"bsonType": ["double", "null"]}
BOOL = {"bsonType": "bool"}
STR_ARR = {"bsonType": "array", "items": STR}


def _schema(props: dict[str, Any], extra: bool = False) -> dict[str, Any]:
    """``$jsonSchema`` requiring every listed property; no others unless ``extra``."""
    props = {"_id": props.get("_id", {"bsonType": ["string", "objectId"]}), **props}
    return {
        "$jsonSchema": {
            "bsonType": "object",
            "required": sorted(props),
            "properties": props,
            "additionalProperties": extra,
        }
    }


SCHEMAS: dict[str, dict[str, Any]] = {
    "raw_issues": _schema(
        {"_id": STR, "issue_id": STR, "repo": STR, "project": STR, "doc": {"bsonType": "object"}}
    ),
    "issues": _schema(
        {
            "_id": STR,
            "issue_id": STR,
            "repo": STR,
            "project": STR,
            "key": STR,
            "jira_id": STR,
            "issue_type": STR_N,
            "is_subtask": BOOL,
            "parent_jira_id": STR_N,
            "priority": STR_N,
            "status": STR_N,
            "status_category": STR_N,
            "resolution": STR_N,
            "created": DATE,
            "updated": DATE_N,
            "resolved": DATE_N,
            "reporter_id": STR_N,
            "creator_id": STR_N,
            "assignee_id": STR_N,
            "components": STR_ARR,
            "labels": STR_ARR,
            "fix_version_ids": STR_ARR,
            "affects_version_ids": STR_ARR,
            "sprint_ids": STR_ARR,
            "story_points": DBL_N,
            "time_original_estimate_s": INT_N,
            "summary_length": INT,
            "description_length": INT,
            "n_changes": INT,
            "n_comments": INT,
            "changelog_total": INT,
            "changelog_complete": BOOL,
            "n_histories_before_created": INT,
        }
    ),
    "issue_changes": _schema(
        {
            "issue_id": STR,
            "project": STR,
            "at": DATE,
            "history_id": STR,
            "seq": INT,
            "author_id": STR_N,
            "field": STR,
            "field_type": STR,
            "from": STR_N,
            "from_string": STR_N,
            "to": STR_N,
            "to_string": STR_N,
            "from_length": INT_N,
            "to_length": INT_N,
        }
    ),
    "comments": _schema(
        {
            "issue_id": STR,
            "project": STR,
            "comment_id": STR,
            "created": DATE,
            "updated": DATE_N,
            "author_id": STR_N,
            "body_length": INT,
        }
    ),
    "versions": _schema(
        {
            "_id": STR,
            "repo": STR,
            "project": STR,
            "version_id": STR,
            "name": STR,
            "release_date": DATE_N,
            "released": BOOL,
            "archived": BOOL,
        }
    ),
    "labels": _schema(
        {
            "_id": STR,
            "issue_id": STR,
            "project": STR,
            "label_version": STR,
            "first_fix_version_ids": STR_ARR,
            "deadline_version_id": STR,
            "release_date": DATE,
            "deadline": DATE,
            "deadline_set_at": DATE,
            "created": DATE,
            "resolved": DATE,
            "days_late": {"bsonType": "double"},
            "late_0d": BOOL,
            "late_1d": BOOL,
            "late_7d": BOOL,
        }
    ),
    "predictions": _schema(
        {
            "_id": STR,
            "issue_id": STR,
            "display_id": STR,
            "project": STR,
            "model_version": STR,
            "model_type": {
                "enum": ["xgboost", "logistic_regression", "random_forest", "prevalence"]
            },
            "tolerance_days": INT,
            "snapshot_time": DATE,
            "split": {"enum": ["train", "validation", "test"]},
            "probability_late": {"bsonType": "double", "minimum": 0, "maximum": 1},
            "threshold": {"bsonType": "double"},
            "predicted_late": BOOL,
            "actual_late": BOOL,
            "created_at": DATE,
        }
    ),
    "models": _schema(
        {
            "_id": STR,
            "model_version": STR,
            "model_type": STR,
            "tolerance_days": INT,
            "current": BOOL,
            "params": {"bsonType": ["object", "null"]},
            "config_index": INT,
            "cv_auc_pr": {"bsonType": "array", "items": {"bsonType": "double"}},
            "cv_auc_pr_mean": {"bsonType": "double"},
            "platt_a": {"bsonType": "double"},
            "platt_b": {"bsonType": "double"},
            "threshold": {"bsonType": "double"},
            "oof_f1": {"bsonType": "double"},
            "n_train_final": INT,
            "features": STR_ARR,
            "label_version": STR,
            "test_cutoff": DATE,
            "artifact_path": STR,
            "git_commit": STR,
            "created_at": DATE,
        }
    ),
    "explanations": _schema(
        {
            "_id": STR,
            "issue_id": STR,
            "display_id": STR,
            "model_version": STR,
            "tolerance_days": INT,
            "snapshot_time": DATE,
            "base_value": {"bsonType": "double"},
            "model_output": {"bsonType": "double"},
            "additivity_error": {"bsonType": "double", "minimum": 0},
            "contributions": {
                "bsonType": "array",
                "items": {
                    "bsonType": "object",
                    "required": ["feature", "value", "shap", "rank"],
                    "additionalProperties": False,
                    "properties": {
                        "feature": STR,
                        "value": DBL_N,
                        "shap": {"bsonType": "double"},
                        "rank": INT,
                    },
                },
            },
            "statements": {
                "bsonType": "array",
                "items": {
                    "bsonType": "object",
                    "required": ["text", "feature", "shap"],
                    "additionalProperties": False,
                    "properties": {"text": STR, "feature": STR, "shap": {"bsonType": "double"}},
                },
            },
            "template_version": STR,
            "created_at": DATE,
        }
    ),
    "feature_importance": _schema(
        {
            "_id": STR,
            "model_version": STR,
            "tolerance_days": INT,
            "feature": STR,
            "mean_abs_shap": {"bsonType": "double", "minimum": 0},
            "rank": INT,
            "n_predictions": INT,
        }
    ),
    "exclusions": _schema(
        {"issue_id": STR, "project": STR_N, "stage": STR, "reason": STR, "run_id": STR}
    ),
    "pipeline_runs": _schema(
        {"_id": STR, "stage": STR, "started": DATE, "finished": DATE_N, "summary": {}}, extra=True
    ),
}

INDEXES: dict[str, list[IndexModel]] = {
    "raw_issues": [IndexModel([("project", ASCENDING)])],
    "issues": [
        IndexModel([("project", ASCENDING), ("created", ASCENDING)]),
        IndexModel([("key", ASCENDING)], unique=True),
    ],
    "issue_changes": [
        IndexModel(
            [("issue_id", ASCENDING), ("history_id", ASCENDING), ("seq", ASCENDING)], unique=True
        ),
        IndexModel([("issue_id", ASCENDING), ("at", ASCENDING)]),
        IndexModel([("project", ASCENDING), ("field", ASCENDING), ("at", ASCENDING)]),
    ],
    "comments": [
        IndexModel([("issue_id", ASCENDING), ("comment_id", ASCENDING)], unique=True),
        IndexModel([("project", ASCENDING), ("created", ASCENDING)]),
    ],
    "versions": [IndexModel([("project", ASCENDING), ("version_id", ASCENDING)], unique=True)],
    "labels": [IndexModel([("project", ASCENDING), ("deadline_set_at", ASCENDING)])],
    "predictions": [
        IndexModel(
            [
                ("model_version", ASCENDING),
                ("tolerance_days", ASCENDING),
                ("split", ASCENDING),
                ("probability_late", ASCENDING),
            ]
        ),
        IndexModel([("issue_id", ASCENDING)]),
        IndexModel(
            [("display_id", ASCENDING), ("model_version", ASCENDING), ("tolerance_days", ASCENDING)]
        ),
    ],
    "models": [
        IndexModel(
            [("model_type", ASCENDING), ("tolerance_days", ASCENDING), ("current", ASCENDING)]
        )
    ],
    "explanations": [
        IndexModel([("model_version", ASCENDING), ("tolerance_days", ASCENDING)]),
        IndexModel([("issue_id", ASCENDING)]),
    ],
    "feature_importance": [
        IndexModel(
            [("model_version", ASCENDING), ("tolerance_days", ASCENDING), ("rank", ASCENDING)]
        )
    ],
    "exclusions": [
        IndexModel([("run_id", ASCENDING), ("stage", ASCENDING), ("reason", ASCENDING)]),
        IndexModel([("issue_id", ASCENDING)]),
    ],
    "pipeline_runs": [],
}

#: Raw documents are kept only for re-cleaning; zstd roughly halves their disk use vs snappy.
STORAGE_ENGINE: dict[str, dict[str, Any]] = {
    "raw_issues": {"wiredTiger": {"configString": "block_compressor=zstd"}}
}


def ensure_collections(db: Database) -> None:
    """Create missing collections with their validators, update validators on existing ones,
    and create indexes. Safe to run repeatedly."""
    existing = set(db.list_collection_names())
    for name, validator in SCHEMAS.items():
        if name in existing:
            db.command(
                "collMod",
                name,
                validator=validator,
                validationLevel="strict",
                validationAction="error",
            )
        else:
            db.create_collection(
                name,
                validator=validator,
                validationLevel="strict",
                validationAction="error",
                **({"storageEngine": STORAGE_ENGINE[name]} if name in STORAGE_ENGINE else {}),
            )
        if INDEXES[name]:
            db[name].create_indexes(INDEXES[name])
