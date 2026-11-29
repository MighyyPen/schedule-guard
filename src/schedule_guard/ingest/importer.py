"""Stage 2a: import the selected projects' raw issues from the archive into ``raw_issues``.

Streams the archive once, keeps only documents whose current project is in
``SELECTED_PROJECTS``, and upserts them by ``issue_id`` (so a re-run replaces, never duplicates).
A duplicate inside the archive keeps the copy with the latest ``updated`` time and records the
other as a ``duplicate_issue`` exclusion. Aborts before the disk fills up.
"""

from __future__ import annotations

import gc
import shutil
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from pymongo import ReplaceOne
from pymongo.database import Database

from schedule_guard.clean.exclusions import exclusion_record
from schedule_guard.clean.normalise import make_issue_id
from schedule_guard.ingest.archive import ArchiveDoc, iter_archive, open_archive_in_zip
from schedule_guard.ingest.dataset import ARCHIVE_MEMBER

MIN_FREE_BYTES = 2 * 1024**3
BATCH = 500


class DiskSpaceError(RuntimeError):
    """Raised when free disk space falls below ``MIN_FREE_BYTES`` during import."""


@dataclass
class ImportResult:
    """Counts from one import run."""

    imported: Counter = field(default_factory=Counter)  # project -> raw issues stored
    duplicates: Counter = field(default_factory=Counter)  # project -> duplicate copies dropped
    raw_bytes: Counter = field(default_factory=Counter)  # project -> BSON bytes stored


def select_raw(
    docs: Iterable[ArchiveDoc], selected: Iterable[tuple[str, str]]
) -> Iterable[tuple[str, str, str, Mapping, int]]:
    """Yield ``(issue_id, repo, project, decoded_doc, raw_size)`` for selected projects only.

    Decoding is skipped for collections (repositories) with no selected project. Pure apart from
    consuming ``docs``.
    """
    selected = set(selected)
    repos = {r for r, _ in selected}
    for d in docs:
        if d.collection not in repos:
            continue
        doc = d.decode()
        project = ((doc.get("fields") or {}).get("project") or {}).get("key")
        if (d.collection, project) in selected and doc.get("id") is not None:
            yield (
                make_issue_id(d.collection, str(doc["id"])),
                d.collection,
                project,
                doc,
                len(d.raw),
            )


def import_raw(
    db: Database,
    zip_path: Path,
    selected: Iterable[tuple[str, str]],
    run_id: str,
    disk_path: Path = Path("."),
) -> ImportResult:
    """Import raw issues of ``selected`` projects from the dataset zip into ``raw_issues``."""
    selected = tuple(selected)
    repos = {r for r, _ in selected}
    projects = [p for _, p in selected]
    db.raw_issues.delete_many({"project": {"$in": projects}})
    db.exclusions.delete_many({"stage": "import", "project": {"$in": projects}})

    res = ImportResult()
    seen_updated: dict[str, str] = {}
    ops: list[ReplaceOne] = []
    excl: list[dict] = []
    gc.disable()  # see reports/stage1_feasibility: GC rescans slow long passes ~28x
    try:
        stream = open_archive_in_zip(zip_path, ARCHIVE_MEMBER)
        docs = iter_archive(stream, include=lambda _db, c: c in repos)
        for issue_id, repo, project, doc, size in select_raw(docs, selected):
            updated = str((doc.get("fields") or {}).get("updated") or "")
            if issue_id in seen_updated:
                res.duplicates[project] += 1
                excl.append(exclusion_record(issue_id, project, "duplicate_issue", run_id))
                if updated <= seen_updated[issue_id]:
                    continue  # keep the copy already stored
                res.imported[project] -= 1  # the replacement below supersedes it
            seen_updated[issue_id] = updated
            raw = {"_id": issue_id, "issue_id": issue_id, "repo": repo, "project": project}
            ops.append(ReplaceOne({"_id": issue_id}, {**raw, "doc": doc}, upsert=True))
            res.imported[project] += 1
            res.raw_bytes[project] += size
            if len(ops) >= BATCH:
                _flush(db, ops, excl, disk_path)
        _flush(db, ops, excl, disk_path)
    finally:
        gc.enable()
    return res


def _flush(db: Database, ops: list, excl: list, disk_path: Path) -> None:
    if ops:
        db.raw_issues.bulk_write(ops, ordered=False)
        ops.clear()
    if excl:
        db.exclusions.insert_many(excl)
        excl.clear()
    if shutil.disk_usage(disk_path).free < MIN_FREE_BYTES:
        raise DiskSpaceError(f"less than {MIN_FREE_BYTES / 1024**3:.0f} GB free; import stopped")
