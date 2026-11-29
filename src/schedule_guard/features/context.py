"""Per-project lookup structures shared by the feature groups (pure; built from records).

``ProjectContext`` indexes one project's clean records once, so each snapshot's features are
cheap to compute. It holds *all* history, including events after any snapshot. **Every lookup
takes the snapshot time ``s`` and only counts what happened at or before it**; the leakage tests
(``tests/leakage/``) check every feature.

Whether an issue is resolved at ``s`` comes from its ``resolution`` changelog, **not** from
``issues.resolved``. Jira resets the final resolution date when an issue is reopened, so the
final value can say "open at s" for an issue that was resolved at ``s`` and reopened later.
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

import numpy as np

from schedule_guard.features.history import intervals, person_id, scalar_at, sort_changes

#: Changelog fields the features read (everything else only counts towards activity totals).
FIELDS = (
    "issuetype", "priority", "assignee", "reporter", "timeoriginalestimate", "summary",
    "description", "Component", "labels", "Version", "Fix Version", "Link", "status",
    "resolution",
)  # fmt: skip

INF = datetime.max
Period = tuple[datetime, datetime | None]  # [start, end); None = still running


@dataclass(frozen=True)
class Snapshot:
    """One prediction point: the issue, the snapshot time, and the fix versions committed to."""

    issue_id: str
    time: datetime
    commitment_version_ids: tuple[str, ...]


class OpenCounter:
    """Counts periods ``[start, end)`` that contain a time, in O(log n)."""

    def __init__(self, periods: Iterable[Period]):
        ps = list(periods)
        self.starts = sorted(p[0] for p in ps)
        self.ends = sorted(p[1] or INF for p in ps)

    def at(self, s: datetime) -> int:
        """Number of periods with ``start <= s < end``."""
        return bisect_right(self.starts, s) - bisect_right(self.ends, s)

    def started_in(self, lo: datetime, s: datetime) -> int:
        """Number of periods that started in ``(lo, s]``."""
        return bisect_right(self.starts, s) - bisect_right(self.starts, lo)


class KnownOutcomes:
    """Late/on-time outcomes of labelled issues, indexed by when each became known.

    An outcome is known at ``s`` once the issue was resolved **and** its deadline had passed,
    both at or before ``s`` (``known_at = max(resolved, deadline)``).
    """

    def __init__(self, labels: Iterable[Mapping[str, Any]]):
        rows = sorted(
            (max(lab["resolved"], lab["deadline"]), lab["resolved"], bool(lab["late_0d"]),
             lab["issue_id"])
            for lab in labels
        )  # fmt: skip
        self.known = np.array([r[0] for r in rows], dtype="datetime64[us]")
        self.resolved = np.array([r[1] for r in rows], dtype="datetime64[us]")
        self.late = np.array([r[2] for r in rows], dtype=bool)
        self.ids = [r[3] for r in rows]
        self.pos = {iid: k for k, iid in enumerate(self.ids)}

    def _prefix(self, s: datetime) -> int:
        return int(np.searchsorted(self.known, np.datetime64(s, "us"), side="right"))

    def late_counts(
        self, s: datetime, exclude: str, known_after: datetime | None = None
    ) -> tuple[int, int]:
        """``(n_known, n_late)`` among outcomes known at ``s``, optionally only those that
        became known after ``known_after``; ``exclude`` (the issue being predicted) never counts.

        Windowing on when the outcome became known, not on resolution time, avoids a bias: an
        on-time issue's outcome is only known once its release day passes, so a window on
        resolution time would hold mostly late issues.
        """
        k = self._prefix(s)
        if known_after is None:
            mask = np.ones(k, dtype=bool)
        else:
            mask = self.known[:k] > np.datetime64(known_after, "us")
        j = self.pos.get(exclude)
        if j is not None and j < k:
            mask = mask.copy()
            mask[j] = False
        return int(mask.sum()), int(self.late[:k][mask].sum())


def resolution_periods(
    changes: Sequence[Mapping[str, Any]], final_resolved: datetime | None
) -> list[Period]:
    """Periods during which the issue was resolved, from its ``resolution`` changelog.

    A change setting a resolution starts a period; one clearing it (reopen) ends it. With no
    resolution changes, a final resolution date counts as resolved from then on.
    """
    ordered = sort_changes(changes)
    if not ordered:
        return [(final_resolved, None)] if final_resolved else []
    out: list[Period] = []
    start: datetime | None = None
    if ordered[0].get("from"):  # resolved before its first recorded resolution change
        start = datetime.min
    for c in ordered:
        if c.get("to") and start is None:
            start = c["at"]
        elif not c.get("to") and start is not None:
            out.append((start, c["at"]))
            start = None
    if start is not None:
        out.append((start, None))
    return out


def _overlaps(a: Sequence[Period], b: Sequence[Period]) -> list[Period]:
    out: list[Period] = []
    for s1, e1 in a:
        for s2, e2 in b:
            lo, hi = max(s1, s2), min(e1 or INF, e2 or INF)
            if lo < hi:
                out.append((lo, None if hi == INF else hi))
    return out


@dataclass
class ProjectContext:
    """Indexed clean records of one project (see :func:`build_context`)."""

    project: str
    issues: dict[str, Mapping[str, Any]]
    changes: dict[str, dict[str, list[Mapping[str, Any]]]]  # issue -> field -> changes
    change_times: dict[str, list[datetime]]  # issue -> sorted times of all changes
    change_authors: dict[str, list[tuple[datetime, str | None]]]  # sorted by time
    comments: dict[str, list[tuple[datetime, str | None]]]  # sorted by time
    created_sorted: list[datetime]
    resolved_periods: dict[str, list[Period]]
    resolved_counter: OpenCounter  # all issues: resolved at s?
    labels: list[Mapping[str, Any]]  # this project's labels (other issues' outcomes)
    outcomes: KnownOutcomes | None = None
    outcomes_by_assignee: dict[str, KnownOutcomes] = field(default_factory=dict)
    version_member: dict[str, OpenCounter] = field(default_factory=dict)
    version_member_resolved: dict[str, OpenCounter] = field(default_factory=dict)
    version_first_start: dict[str, list[datetime]] = field(default_factory=dict)
    assignee_member: dict[str, OpenCounter] = field(default_factory=dict)
    assignee_member_resolved: dict[str, OpenCounter] = field(default_factory=dict)
    creator_created: dict[str, list[datetime]] = field(default_factory=dict)
    assignee_at_snapshot: dict[str, str | None] = field(default_factory=dict)  # labelled issues

    def field_changes(self, issue_id: str, fld: str) -> list[Mapping[str, Any]]:
        return self.changes.get(issue_id, {}).get(fld, [])

    def is_resolved_at(self, issue_id: str, s: datetime) -> bool:
        return any(a <= s < (b or INF) for a, b in self.resolved_periods.get(issue_id, []))


def assignee_at(ctx: ProjectContext, issue_id: str, s: datetime) -> str | None:
    """The issue's assignee (anonymised id) at time ``s``."""
    ch = ctx.field_changes(issue_id, "assignee")
    if ch:
        return person_id(scalar_at(ch, None, s))
    return ctx.issues[issue_id].get("assignee_id")


def build_context(
    project: str,
    issues: Iterable[Mapping[str, Any]],
    changes: Iterable[Mapping[str, Any]],
    comments: Iterable[Mapping[str, Any]],
    labels: Iterable[Mapping[str, Any]],
) -> ProjectContext:
    """Index one project's records (``issues``, ``issue_changes``, ``comments``, ``labels``
    documents; only the fields the features use are needed)."""
    iss = {i["issue_id"]: i for i in issues}
    by_field: dict[str, dict[str, list]] = defaultdict(lambda: defaultdict(list))
    times: dict[str, list[datetime]] = defaultdict(list)
    authors: dict[str, list[tuple[datetime, str | None]]] = defaultdict(list)
    for c in changes:
        iid = c["issue_id"]
        if iid not in iss:
            continue
        times[iid].append(c["at"])
        authors[iid].append((c["at"], c.get("author_id")))
        if c["field"] in FIELDS:
            by_field[iid][c["field"]].append(c)
    com: dict[str, list[tuple[datetime, str | None]]] = defaultdict(list)
    for c in comments:
        if c["issue_id"] in iss:
            com[c["issue_id"]].append((c["created"], c.get("author_id")))
    for t in times.values():
        t.sort()
    for d in (authors, com):
        for v in d.values():
            v.sort(key=lambda x: x[0])
    changes_by = {k: dict(v) for k, v in by_field.items()}

    res_periods = {
        iid: resolution_periods(changes_by.get(iid, {}).get("resolution", []), i.get("resolved"))
        for iid, i in iss.items()
    }
    ctx = ProjectContext(
        project=project,
        issues=iss,
        changes=changes_by,
        change_times=dict(times),
        change_authors=dict(authors),
        comments=dict(com),
        created_sorted=sorted(i["created"] for i in iss.values()),
        resolved_periods=res_periods,
        resolved_counter=OpenCounter(p for ps in res_periods.values() for p in ps),
        labels=[lab for lab in labels if lab["issue_id"] in iss],
    )

    vm: dict[str, list[Period]] = defaultdict(list)
    vmr: dict[str, list[Period]] = defaultdict(list)
    am: dict[str, list[Period]] = defaultdict(list)
    amr: dict[str, list[Period]] = defaultdict(list)
    cc: dict[str, list[datetime]] = defaultdict(list)
    for iid, i in iss.items():
        rp = res_periods[iid]
        fv = intervals(ctx.field_changes(iid, "Fix Version"), i.get("fix_version_ids") or [],
                       i["created"], delta=True)  # fmt: skip
        for vid, start, end in fv:
            vm[vid].append((start, end))
            vmr[vid].extend(_overlaps([(start, end)], rp))
        final = [f"<<|author_key|{i['assignee_id']}|>>"] if i.get("assignee_id") else []
        for raw, start, end in intervals(ctx.field_changes(iid, "assignee"), final,
                                         i["created"], delta=False):  # fmt: skip
            pid = person_id(raw)
            if pid:
                am[pid].append((start, end))
                amr[pid].extend(_overlaps([(start, end)], rp))
        if i.get("creator_id"):
            cc[i["creator_id"]].append(i["created"])
    ctx.version_member = {v: OpenCounter(p) for v, p in vm.items()}
    ctx.version_member_resolved = {v: OpenCounter(p) for v, p in vmr.items()}
    ctx.version_first_start = {v: sorted(s for s, _ in p) for v, p in vm.items()}
    ctx.assignee_member = {p: OpenCounter(v) for p, v in am.items()}
    ctx.assignee_member_resolved = {p: OpenCounter(v) for p, v in amr.items()}
    ctx.creator_created = {p: sorted(v) for p, v in cc.items()}
    ctx.assignee_at_snapshot = {
        lab["issue_id"]: assignee_at(ctx, lab["issue_id"], lab["deadline_set_at"])
        for lab in ctx.labels
    }
    ctx.outcomes = KnownOutcomes(ctx.labels)
    by_a: dict[str, list] = defaultdict(list)
    for lab in ctx.labels:
        a = ctx.assignee_at_snapshot.get(lab["issue_id"])
        if a:
            by_a[a].append(lab)
    ctx.outcomes_by_assignee = {a: KnownOutcomes(v) for a, v in by_a.items()}
    return ctx


def count_le(sorted_times: Sequence[datetime], s: datetime) -> int:
    """How many times are ``<= s``."""
    return bisect_right(sorted_times, s)


def count_lt(sorted_times: Sequence[datetime], s: datetime) -> int:
    """How many times are ``< s``."""
    return bisect_left(sorted_times, s)
