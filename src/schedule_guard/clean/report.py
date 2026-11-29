"""Exclusion and data-quality report, computed from what is stored in MongoDB.

Reading the stored collections (not in-memory counters) means every number in the report traces
back to records anyone can query.
"""

from __future__ import annotations

import csv
from pathlib import Path

from pymongo.database import Database

from schedule_guard.clean.exclusions import REASONS, STAGE_ORDER

#: After each stage, the waterfall must equal the documents stored in this collection.
STAGE_OUTPUT: dict[str, str] = {"clean": "issues", "label": "labels"}


def exclusion_rows(
    db: Database, projects: list[str], stages: tuple[str, ...] = ("import", "clean")
) -> list[dict]:
    """Waterfall rows per project: start count, one row per reason in ``stages``, and a
    checkpoint after each stage that has a stored output (raises if they disagree)."""
    rows = []
    for p in projects:
        n_dup = db.exclusions.count_documents({"project": p, "reason": "duplicate_issue"})
        n = db.raw_issues.count_documents({"project": p}) + n_dup
        rows.append(_row(p, "archive", "issues in archive (current project)", n, 0, n))
        for stage in STAGE_ORDER:
            if stage not in stages:
                continue
            for code, reason in REASONS.items():
                if reason.stage != stage:
                    continue
                dropped = db.exclusions.count_documents({"project": p, "reason": code})
                rows.append(_row(p, stage, code, n, dropped, n - dropped))
                n -= dropped
            if stage in STAGE_OUTPUT:
                coll = STAGE_OUTPUT[stage]
                stored = db[coll].count_documents({"project": p})
                if stored != n:
                    raise AssertionError(
                        f"{p}: waterfall at {n} after {stage}, {coll} has {stored}"
                    )
                rows.append(_row(p, stage, f"{coll} stored", n, 0, n))
    return rows


def _row(project: str, stage: str, step: str, before: int, dropped: int, after: int) -> dict:
    return {
        "project": project,
        "stage": stage,
        "step": step,
        "n_before": before,
        "n_dropped": dropped,
        "n_after": after,
        "drop_rate": f"{dropped / before:.4f}" if before else "0.0000",
    }


def quality_rows(db: Database, projects: list[str]) -> list[dict]:
    """Data-quality flags on clean issues (kept, but reported and usable as filters later)."""
    out = []
    for p in projects:
        q = {"project": p}
        n = db.issues.count_documents(q)
        flags = {
            "changelog_incomplete": {"changelog_complete": False},
            "history_before_created": {"n_histories_before_created": {"$gt": 0}},
            "unresolved": {"resolved": None},
            "subtask": {"is_subtask": True},
            "no_fix_version_now": {"fix_version_ids": []},
        }
        for name, cond in flags.items():
            k = db.issues.count_documents({**q, **cond})
            out.append({"project": p, "flag": name, "n_issues": n, "n_flagged": k,
                        "share": f"{k / n:.4f}" if n else "0.0000"})  # fmt: skip
        for coll in ("issue_changes", "comments"):
            out.append({"project": p, "flag": f"{coll}_stored", "n_issues": n,
                        "n_flagged": db[coll].count_documents(q), "share": ""})  # fmt: skip
        out.append({"project": p, "flag": "versions_stored", "n_issues": n,
                    "n_flagged": db.versions.count_documents(q), "share": ""})  # fmt: skip
    return out


def write_csv(rows: list[dict], path: Path) -> None:
    """Write dict rows to CSV (header from the first row)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
