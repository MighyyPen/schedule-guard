"""Stage 2b: normalise ``raw_issues`` into the clean collections and record exclusions.

Reads raw issues project by project, applies :func:`normalise_issue`, and rewrites ``issues``,
``issue_changes``, ``comments`` and ``versions`` for the selected projects (so a re-run gives the
same result, not duplicates). Dropped issues go to ``exclusions`` with a reason code.
"""

from __future__ import annotations

import gc
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from pymongo import InsertOne, UpdateOne
from pymongo.database import Database

from schedule_guard.clean.exclusions import exclusion_record
from schedule_guard.clean.normalise import normalise_issue
from schedule_guard.ingest.feasibility import FieldIds

BATCH = 500


@dataclass
class CleanResult:
    """Counts from one clean run, per project."""

    raw: Counter = field(default_factory=Counter)
    kept: Counter = field(default_factory=Counter)
    excluded: Counter = field(default_factory=Counter)  # (project, reason) -> n
    changes: Counter = field(default_factory=Counter)
    comments: Counter = field(default_factory=Counter)
    changelog_incomplete: Counter = field(default_factory=Counter)
    histories_before_created: Counter = field(default_factory=Counter)


def clean(
    db: Database,
    selected: Iterable[tuple[str, str]],
    field_ids: Mapping[str, FieldIds],
    run_id: str,
) -> CleanResult:
    """Rebuild the clean collections for ``selected`` projects from ``raw_issues``."""
    projects = [p for _, p in selected]
    scope = {"project": {"$in": projects}}
    for coll in ("issues", "issue_changes", "comments", "versions"):
        db[coll].delete_many(scope)
    db.exclusions.delete_many({"stage": "clean", **scope})

    res = CleanResult()
    gc.disable()
    try:
        batches: dict[str, list] = {"issues": [], "issue_changes": [], "comments": []}
        versions: dict[str, dict] = {}
        excl: list[dict] = []
        cursor = db.raw_issues.find(scope, batch_size=200).sort("_id", 1)
        for raw in cursor:
            project, repo = raw["project"], raw["repo"]
            res.raw[project] += 1
            n = normalise_issue(raw["doc"], repo, field_ids.get(repo, FieldIds()))
            if n.issue is None:
                assert n.excluded is not None
                res.excluded[(project, n.excluded)] += 1
                excl.append(exclusion_record(raw["issue_id"], project, n.excluded, run_id))
                continue
            res.kept[project] += 1
            res.changes[project] += len(n.changes)
            res.comments[project] += len(n.comments)
            res.changelog_incomplete[project] += not n.issue["changelog_complete"]
            res.histories_before_created[project] += n.issue["n_histories_before_created"] > 0
            batches["issues"].append(InsertOne(n.issue))
            batches["issue_changes"].extend(InsertOne(c) for c in n.changes)
            batches["comments"].extend(InsertOne(c) for c in n.comments)
            for v in n.versions:
                versions[v["_id"]] = v
            if len(batches["issues"]) >= BATCH:
                _flush(db, batches, excl)
        _flush(db, batches, excl)
        if versions:
            db.versions.bulk_write(
                [UpdateOne({"_id": k}, {"$set": v}, upsert=True) for k, v in versions.items()],
                ordered=False,
            )
    finally:
        gc.enable()
    return res


def _flush(db: Database, batches: dict[str, list], excl: list) -> None:
    for coll, ops in batches.items():
        if ops:
            db[coll].bulk_write(ops, ordered=False)
            ops.clear()
    if excl:
        db.exclusions.insert_many(excl)
        excl.clear()
