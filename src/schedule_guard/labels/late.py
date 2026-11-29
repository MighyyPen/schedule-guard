"""The late label (ADR 0003; full specification in ``docs/label_spec.md``).

An issue is labelled only if it was **completed** and had a **deadline known before it was
resolved**: the release date of the first fix version it was assigned. It is *late at tolerance
t* if it was resolved more than ``t`` days after the end (24:00 UTC) of that release day.

Pure functions over clean records (``issues``, ``issue_changes``, ``versions``); no database
access. Labels may use the outcome (resolution time, final release dates); features may not.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from schedule_guard.config import LATE_TOLERANCE_DAYS
from schedule_guard.ingest.feasibility import is_completed

#: Bump when the label rules change, so stored labels and everything built on them can be traced.
LABEL_VERSION = "late-v1"

FIX_VERSION_FIELD = "Fix Version"

#: Eligibility exclusions, in the order they are checked (the exclusion waterfall's order).
LABEL_EXCLUSIONS: tuple[tuple[str, str], ...] = (
    ("unresolved", "Not resolved at crawl (January 2022), so the outcome is unknown."),
    (
        "not_completed",
        "Resolved without the work being done (e.g. Duplicate, Won't Fix), so lateness is "
        "meaningless.",
    ),
    ("no_fix_version", "Never assigned a fix version, so there is no deadline."),
    (
        "fix_version_set_at_or_after_resolution",
        "The first fix version was assigned at or after resolution: bookkeeping, not a plan.",
    ),
    (
        "fix_version_without_release_date",
        "No version in the first assigned set has a release date, so there is no deadline date.",
    ),
    (
        "fix_version_set_after_release",
        "The first fix version was assigned after that version's release day had ended: "
        "retrospective, not a plan.",
    ),
)


@dataclass(frozen=True)
class Label:
    """The late label for one eligible issue, with everything needed to trace it."""

    issue_id: str
    project: str
    first_fix_version_ids: tuple[str, ...]
    deadline_version_id: str
    release_date: datetime  # midnight UTC of the release day
    deadline: datetime  # end of the release day: release_date + 1 day
    deadline_set_at: datetime  # when the first fix version was assigned
    created: datetime
    resolved: datetime
    days_late: float  # (resolved - deadline) in days; negative = early
    late: Mapping[int, bool]  # tolerance (days) -> late?

    def to_record(self) -> dict[str, Any]:
        """The ``labels`` collection document (see ``docs/data_model.md``)."""
        return {
            "_id": self.issue_id,
            "issue_id": self.issue_id,
            "project": self.project,
            "label_version": LABEL_VERSION,
            "first_fix_version_ids": list(self.first_fix_version_ids),
            "deadline_version_id": self.deadline_version_id,
            "release_date": self.release_date,
            "deadline": self.deadline,
            "deadline_set_at": self.deadline_set_at,
            "created": self.created,
            "resolved": self.resolved,
            "days_late": self.days_late,
            **{f"late_{t}d": v for t, v in self.late.items()},
        }


def first_fix_versions(
    final_ids: Iterable[str], changes: Sequence[Mapping[str, Any]], created: datetime
) -> tuple[datetime, tuple[str, ...]] | None:
    """When the issue was first given fix versions, and which ones.

    Jira records each Fix Version change as one item that adds (``to``) or removes (``from``)
    one version id. Undoing every change, newest first, from the final set gives the set at
    creation; if that is non-empty it was set at ``created``. Otherwise the first change that adds
    a version is the first assignment.

    Args:
        final_ids: the issue's fix version ids at crawl.
        changes: its ``issue_changes`` records for the Fix Version field (any order).
        created: the issue's creation time.
    """
    fv = sorted((c for c in changes if c.get("field") == FIX_VERSION_FIELD), key=_change_order)
    state = set(final_ids)
    for c in reversed(fv):
        if c.get("to"):
            state.discard(str(c["to"]))
        if c.get("from"):
            state.add(str(c["from"]))
    if state:
        return created, tuple(sorted(state))
    for c in fv:
        if c.get("to"):
            return c["at"], (str(c["to"]),)
    return None


def _change_order(c: Mapping[str, Any]) -> tuple:
    """Chronological order; ties broken by numeric history id, then item position."""
    hid = str(c.get("history_id") or "")
    return (c["at"], int(hid) if hid.isdigit() else -1, hid, c.get("seq", 0))


def label_issue(
    issue: Mapping[str, Any],
    fix_version_changes: Sequence[Mapping[str, Any]],
    release_dates: Mapping[str, datetime],
    tolerances: Sequence[int] = LATE_TOLERANCE_DAYS,
) -> Label | str:
    """Label one clean issue, or return the exclusion reason code (see ``LABEL_EXCLUSIONS``).

    Args:
        issue: an ``issues`` record.
        fix_version_changes: its ``issue_changes`` records for the Fix Version field.
        release_dates: version id -> release day (midnight UTC) for the issue's repository;
            versions without a release date are simply absent.
        tolerances: tolerances in days (default: the fixed ``LATE_TOLERANCE_DAYS``).
    """
    resolved = issue.get("resolved")
    if resolved is None:
        return "unresolved"
    if not is_completed(issue.get("resolution")):
        return "not_completed"
    first = first_fix_versions(issue.get("fix_version_ids") or [], fix_version_changes,
                               issue["created"])  # fmt: skip
    if first is None:
        return "no_fix_version"
    set_at, ids = first
    if set_at >= resolved:
        return "fix_version_set_at_or_after_resolution"
    dated = [(release_dates[i], i) for i in ids if i in release_dates]
    if not dated:
        return "fix_version_without_release_date"
    release_date, version_id = min(dated)  # earliest-released = the first commitment
    deadline = release_date + timedelta(days=1)
    if set_at >= deadline:
        return "fix_version_set_after_release"
    days_late = (resolved - deadline).total_seconds() / 86400.0
    return Label(
        issue_id=issue["issue_id"],
        project=issue["project"],
        first_fix_version_ids=ids,
        deadline_version_id=version_id,
        release_date=release_date,
        deadline=deadline,
        deadline_set_at=set_at,
        created=issue["created"],
        resolved=resolved,
        days_late=days_late,
        late={t: days_late > t for t in tolerances},
    )
