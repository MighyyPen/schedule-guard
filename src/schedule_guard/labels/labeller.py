"""Stage 3: compute the late label for every clean issue and store it.

Reads ``issues``, their Fix Version ``issue_changes`` and ``versions`` per project, applies the
pure :func:`schedule_guard.labels.late.label_issue`, and rewrites ``labels`` plus the
label-stage ``exclusions`` for the selected projects (re-runs give the same result).
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field

from pymongo.database import Database

from schedule_guard.clean.exclusions import exclusion_record
from schedule_guard.config import LATE_TOLERANCE_DAYS
from schedule_guard.labels.late import FIX_VERSION_FIELD, Label, label_issue

BATCH = 1000


@dataclass
class LabelResult:
    """Counts from one labelling run."""

    issues: Counter = field(default_factory=Counter)
    labelled: Counter = field(default_factory=Counter)
    late: Counter = field(default_factory=Counter)  # (project, tolerance) -> late count
    excluded: Counter = field(default_factory=Counter)  # (project, reason) -> n


def label_projects(db: Database, selected: Iterable[tuple[str, str]], run_id: str) -> LabelResult:
    """Label every clean issue of the ``selected`` (repo, project) pairs."""
    selected = tuple(selected)
    projects = [p for _, p in selected]
    db.labels.delete_many({"project": {"$in": projects}})
    db.exclusions.delete_many({"stage": "label", "project": {"$in": projects}})
    res = LabelResult()
    for repo, project in selected:
        release = {
            v["version_id"]: v["release_date"]
            for v in db.versions.find({"repo": repo, "release_date": {"$ne": None}})
        }
        fv_changes: dict[str, list[dict]] = defaultdict(list)
        for c in db.issue_changes.find(
            {"project": project, "field": FIX_VERSION_FIELD},
            {"issue_id": 1, "at": 1, "history_id": 1, "seq": 1, "field": 1, "from": 1, "to": 1},
        ):
            fv_changes[c["issue_id"]].append(c)
        labels, excl = [], []
        for issue in db.issues.find({"project": project}).sort("_id", 1):
            res.issues[project] += 1
            out = label_issue(issue, fv_changes.get(issue["issue_id"], []), release)
            if isinstance(out, Label):
                res.labelled[project] += 1
                for t in LATE_TOLERANCE_DAYS:
                    res.late[(project, t)] += out.late[t]
                labels.append(out.to_record())
            else:
                res.excluded[(project, out)] += 1
                excl.append(exclusion_record(issue["issue_id"], project, out, run_id))
            if len(labels) >= BATCH:
                db.labels.insert_many(labels)
                labels.clear()
            if len(excl) >= BATCH:
                db.exclusions.insert_many(excl)
                excl.clear()
        if labels:
            db.labels.insert_many(labels)
        if excl:
            db.exclusions.insert_many(excl)
    return res
