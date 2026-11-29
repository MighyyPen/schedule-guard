"""Stage 1 data feasibility: deadline coverage and late-class balance per Jira project.

For every issue we reconstruct, from its changelog, the *first* deadline it was given by each
candidate deadline source, and when that deadline was set. A deadline counts only if it was
known before the issue was resolved (no hindsight). Lateness compares the resolution date with
that original deadline at each tolerance in ``LATE_TOLERANCE_DAYS``.

This module measures *feasibility* only. The definitive late-label definition is written in
stage 3 (``docs/label_spec.md``); the rules here are the candidates it will choose between.

All functions are pure: they take decoded issue documents and return plain data, so they can be
tested without MongoDB or the 6 GB archive.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from schedule_guard.config import LATE_TOLERANCE_DAYS

#: Deadline sources measured. ``due`` and ``target_end`` are date fields on the issue;
#: ``fix_version`` uses the release date of the first fix version assigned; ``sprint`` uses the
#: planned end date of the first sprint the issue was put in.
DEADLINE_SOURCES: tuple[str, ...] = ("due", "target_end", "fix_version", "sprint")

#: Resolutions that mean the work was *not* completed, so "late" is meaningless. Matched
#: case-insensitively as substrings. Provisional: the cleaning stage owns the final list.
NON_COMPLETION_RESOLUTIONS: tuple[str, ...] = (
    "duplicate",
    "won't",
    "wont",
    "invalid",
    "cannot reproduce",
    "can't reproduce",
    "incomplete",
    "not a problem",
    "not a bug",
    "abandon",
    "reject",
    "obsolete",
    "out of date",
    "outdated",
    "declined",
    "works as designed",
    "working as intended",
    "as designed",
    "timed out",
    "auto closed",
    "unresolved",
    "not applicable",
    "redundant",
    "answered",
    "moved",
    "cancel",
    "deferred",
    "later",
    "no fix",
    "user error",
    "support request",
)


# --------------------------------------------------------------------------------------
# Parsing helpers
# --------------------------------------------------------------------------------------


def parse_jira_datetime(value: str | None) -> datetime | None:
    """Parse a Jira timestamp such as ``2021-02-26T17:01:01.000+0000`` (offset kept)."""
    if not value:
        return None
    v = value.strip()
    if v.endswith("Z"):
        v = v[:-1] + "+00:00"
    m = re.match(r"^(.*[T ]\d\d:\d\d(?::\d\d(?:\.\d+)?)?)([+-]\d\d):?(\d\d)$", v)
    if m:
        v = f"{m.group(1)}{m.group(2)}:{m.group(3)}"
    try:
        dt = datetime.fromisoformat(v)
    except ValueError:
        return None
    return dt if dt.tzinfo else None


def parse_jira_date(value: str | None) -> date | None:
    """Parse the date part of a Jira date/datetime string (``2019-05-02`` or longer)."""
    if not value or len(value) < 10:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


_SPRINT_ID = re.compile(r"[\[,]id=(\d+)")
_SPRINT_END = re.compile(r"[\[,]endDate=([^,\]]+)")


def parse_sprint(value: object) -> tuple[str, datetime | None] | None:
    """Return ``(sprint_id, planned_end)`` from a Sprint field value (string or dict form)."""
    if isinstance(value, Mapping):
        sid = value.get("id")
        return (str(sid), parse_jira_datetime(value.get("endDate"))) if sid is not None else None
    if isinstance(value, str):
        m = _SPRINT_ID.search(value)
        if not m:
            return None
        e = _SPRINT_END.search(value)
        end = parse_jira_datetime(e.group(1)) if e and e.group(1) != "<null>" else None
        return m.group(1), end
    return None


def _ids(csv: str | None) -> list[str]:
    return [s.strip() for s in (csv or "").split(",") if s.strip()]


def is_completed(resolution_name: str | None) -> bool:
    """True if a resolution name means the work was done (Fixed, Done, Resolved, …)."""
    if not resolution_name:
        return False
    r = resolution_name.lower()
    return not any(term in r for term in NON_COMPLETION_RESOLUTIONS)


# --------------------------------------------------------------------------------------
# Per-issue facts
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class FieldIds:
    """Repository-specific custom-field ids (from ``jira_field_information.json``)."""

    sprint: tuple[str, ...] = ()
    target_end: tuple[str, ...] = ()
    story_points: tuple[str, ...] = ()
    #: Changelog ``field`` names used for those fields (changelog uses names, not ids).
    sprint_names: tuple[str, ...] = ("Sprint",)
    target_end_names: tuple[str, ...] = ("Target end",)


@dataclass(frozen=True, slots=True)
class Deadline:
    """The first deadline an issue was given by one source, and when it was set.

    For date fields ``value`` is the date itself. For ``fix_version``/``sprint``, ``refs`` holds
    the ids in the first set assigned; their dates are looked up after the full pass (a version
    or sprint is often dated only on other issues) and the earliest is used.
    """

    set_at: datetime
    value: date | None = None
    refs: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class IssueFacts:
    """The minimum per-issue information the feasibility metrics need."""

    repo: str
    project: str
    key: str
    created: datetime
    resolved: datetime | None
    completed: bool
    deadlines: Mapping[str, Deadline]


@dataclass
class ReferenceDates:
    """Release dates of versions and planned end dates of sprints, collected across issues."""

    version_release: dict[tuple[str, str], date] = field(default_factory=dict)
    version_released_flag: dict[tuple[str, str], bool] = field(default_factory=dict)
    sprint_end: dict[tuple[str, str], datetime] = field(default_factory=dict)


def _histories(doc: Mapping) -> list[tuple[datetime, list[Mapping]]]:
    out = []
    for h in (doc.get("changelog") or {}).get("histories") or []:
        t = parse_jira_datetime(h.get("created"))
        if t is not None:
            out.append((t, h.get("items") or []))
    out.sort(key=lambda x: x[0])
    return out


def _first_scalar(
    histories: Sequence[tuple[datetime, list[Mapping]]],
    names: Iterable[str],
    current: str | None,
    created: datetime,
) -> tuple[datetime, str] | None:
    """First non-empty value of a single-valued field and when it was set.

    The value at creation is the ``from`` of the field's first change (or the current value if it
    never changed). If that is empty, the first change setting a non-empty ``to`` wins.
    """
    names = set(names)
    changes = [(t, it) for t, items in histories for it in items if it.get("field") in names]
    initial = changes[0][1].get("from") if changes else current
    if initial:
        return created, str(initial)
    for t, it in changes:
        if it.get("to"):
            return t, str(it["to"])
    return None


def _first_set(
    histories: Sequence[tuple[datetime, list[Mapping]]],
    names: Iterable[str],
    current: Iterable[str],
    created: datetime,
    *,
    delta_items: bool,
) -> tuple[datetime, list[str]] | None:
    """First non-empty value of a multi-valued field (fix versions, sprints) and when set.

    ``delta_items=True``: each changelog item adds (``to``) or removes (``from``) one id, as Jira
    records Fix Version. ``False``: ``from``/``to`` hold the full comma-separated set, as Jira
    records Sprint.
    """
    names = set(names)
    changes = [(t, it) for t, items in histories for it in items if it.get("field") in names]
    if delta_items:
        state = set(current)
        for _, it in reversed(changes):  # undo changes to recover the set at creation
            if it.get("to"):
                state.discard(str(it["to"]))
            if it.get("from"):
                state.add(str(it["from"]))
        if state:
            return created, sorted(state)
        for t, it in changes:
            if it.get("to"):
                return t, [str(it["to"])]
        return None
    initial = _ids(changes[0][1].get("from")) if changes else list(current)
    if initial:
        return created, initial
    for t, it in changes:
        ids = _ids(it.get("to"))
        if ids:
            return t, ids
    return None


def extract_issue_facts(
    doc: Mapping, repo: str, field_ids: FieldIds, refs: ReferenceDates
) -> IssueFacts | None:
    """Extract :class:`IssueFacts` from one decoded Jira issue and add to ``refs`` in place.

    Returns None for documents without a project or creation time.
    """
    f = doc.get("fields") or {}
    project = (f.get("project") or {}).get("key")
    created = parse_jira_datetime(f.get("created"))
    if not project or created is None:
        return None
    resolved = parse_jira_datetime(f.get("resolutiondate"))
    resolution = (f.get("resolution") or {}).get("name")

    # Reference dates: every fix/affects version and sprint object seen anywhere.
    for v in (f.get("fixVersions") or []) + (f.get("versions") or []):
        if v.get("id") is None:
            continue
        k = (project, str(v["id"]))
        rd = parse_jira_date(v.get("releaseDate"))
        if rd is not None:
            refs.version_release[k] = rd
        refs.version_released_flag[k] = bool(v.get("released"))
    current_sprints: list[str] = []
    for fid in field_ids.sprint:
        for sv in f.get(fid) or []:
            parsed = parse_sprint(sv)
            if parsed:
                sid, end = parsed
                current_sprints.append(sid)
                if end is not None:
                    refs.sprint_end[(repo, sid)] = end

    hist = _histories(doc)
    deadlines: dict[str, Deadline] = {}

    due = _first_scalar(hist, ("duedate",), f.get("duedate"), created)
    if due and (d := parse_jira_date(due[1])):
        deadlines["due"] = Deadline(set_at=due[0], value=d)

    for fid in field_ids.target_end:
        te = _first_scalar(hist, field_ids.target_end_names, f.get(fid), created)
        if te and (d := parse_jira_date(te[1])):
            deadlines["target_end"] = Deadline(set_at=te[0], value=d)
            break

    fv_ids = [str(v["id"]) for v in (f.get("fixVersions") or []) if v.get("id") is not None]
    fv = _first_set(hist, ("Fix Version",), fv_ids, created, delta_items=True)
    if fv:
        deadlines["fix_version"] = Deadline(set_at=fv[0], refs=tuple(fv[1]))

    sp = _first_set(hist, field_ids.sprint_names, current_sprints, created, delta_items=False)
    if sp:
        deadlines["sprint"] = Deadline(set_at=sp[0], refs=tuple(sp[1]))

    return IssueFacts(
        repo=repo,
        project=project,
        key=str(doc.get("key", "")),
        created=created,
        resolved=resolved,
        completed=resolved is not None and is_completed(resolution),
        deadlines=deadlines,
    )


# --------------------------------------------------------------------------------------
# Labelling for feasibility + per-project metrics
# --------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class LabelledIssue:
    """A completed issue with a deadline known before resolution, and its lateness in days."""

    repo: str
    project: str
    source: str
    created: datetime
    days_late: float  # resolution minus deadline, in days (negative = early)


def resolve_deadline(
    facts: IssueFacts, source: str, refs: ReferenceDates
) -> tuple[datetime, datetime] | None:
    """Return ``(deadline_instant, set_at)`` for a source, or None if unusable.

    Date-only deadlines (due date, Target end, release date) mean "by the end of that day" in the
    issue's own timezone offset, so the instant is the next midnight. When the first set holds
    several versions/sprints, the earliest dated one is the deadline (the first commitment).
    """
    d = facts.deadlines.get(source)
    if d is None:
        return None
    tz = facts.created.tzinfo
    if source in ("due", "target_end"):
        assert d.value is not None
        day = d.value
    elif source == "fix_version":
        dates = [rd for i in d.refs if (rd := refs.version_release.get((facts.project, i)))]
        if not dates:
            return None
        day = min(dates)
    else:  # sprint
        ends = [e for i in d.refs if (e := refs.sprint_end.get((facts.repo, i)))]
        return (min(ends), d.set_at) if ends else None
    return datetime(day.year, day.month, day.day, tzinfo=tz) + timedelta(days=1), d.set_at


def label_issue(facts: IssueFacts, source: str, refs: ReferenceDates) -> LabelledIssue | None:
    """Label one issue for one source, or None if it is not usable for that source.

    Usable means: completed, has a deadline from ``source``, and the deadline was set strictly
    before resolution (and, for versions/sprints, before the version's release / sprint's end —
    otherwise the assignment is retrospective bookkeeping, not a plan).
    """
    if not facts.completed or facts.resolved is None:
        return None
    r = resolve_deadline(facts, source, refs)
    if r is None:
        return None
    deadline, set_at = r
    if set_at >= facts.resolved or set_at >= deadline:
        return None
    days_late = (facts.resolved - deadline).total_seconds() / 86400.0
    return LabelledIssue(facts.repo, facts.project, source, facts.created, days_late)


def is_late(days_late: float, tolerance_days: int) -> bool:
    """Late at a tolerance: resolved more than ``tolerance_days`` after the deadline."""
    return days_late > tolerance_days


@dataclass(frozen=True)
class ProjectFeasibility:
    """Feasibility metrics for one (repo, project, deadline source)."""

    repo: str
    project: str
    source: str
    n_issues: int
    n_completed: int
    n_labelled: int
    coverage: float  # labelled / completed
    late_rate: Mapping[int, float]  # tolerance -> share late
    first_created: str
    last_created: str
    span_years: float
    test_n: int  # labelled issues in the latest 20% by creation time
    test_late: Mapping[int, int]  # tolerance -> late count in that test slice


def project_feasibility(
    labelled: Sequence[LabelledIssue],
    n_issues: int,
    n_completed: int,
    tolerances: Sequence[int] = LATE_TOLERANCE_DAYS,
    test_fraction: float = 0.2,
) -> ProjectFeasibility | None:
    """Summarise labelled issues of a single (repo, project, source); None if there are none."""
    if not labelled:
        return None
    items = sorted(labelled, key=lambda x: x.created)
    n = len(items)
    test = items[int(n * (1 - test_fraction)) :]
    first, last = items[0].created, items[-1].created
    return ProjectFeasibility(
        repo=items[0].repo,
        project=items[0].project,
        source=items[0].source,
        n_issues=n_issues,
        n_completed=n_completed,
        n_labelled=n,
        coverage=n / n_completed if n_completed else 0.0,
        late_rate={t: sum(is_late(x.days_late, t) for x in items) / n for t in tolerances},
        first_created=first.date().isoformat(),
        last_created=last.date().isoformat(),
        span_years=(last - first).total_seconds() / (365.25 * 86400),
        test_n=len(test),
        test_late={t: sum(is_late(x.days_late, t) for x in test) for t in tolerances},
    )


@dataclass(frozen=True)
class Criteria:
    """Draft qualification thresholds for a project + deadline source (see ADR 0003)."""

    min_labelled: int = 1_000
    min_minority_share: float = 0.10
    min_span_years: float = 2.0
    min_test_minority: int = 30


DEFAULT_CRITERIA = Criteria()


def qualifies(p: ProjectFeasibility, c: Criteria = DEFAULT_CRITERIA) -> list[str]:
    """Return the criteria ``p`` fails (empty list = qualifies)."""
    fails = []
    if p.n_labelled < c.min_labelled:
        fails.append(f"labelled<{c.min_labelled}")
    for t, rate in p.late_rate.items():
        if min(rate, 1 - rate) < c.min_minority_share:
            fails.append(f"minority<{c.min_minority_share:.0%}@{t}d")
    if p.span_years < c.min_span_years:
        fails.append(f"span<{c.min_span_years}y")
    for t, late in p.test_late.items():
        if min(late, p.test_n - late) < c.min_test_minority:
            fails.append(f"test_minority<{c.min_test_minority}@{t}d")
    return fails


@dataclass
class FeasibilityAccumulator:
    """Single-pass accumulator over a stream of issue documents.

    Counts every issue but keeps facts only for completed issues that have at least one candidate
    deadline, so a 2.7M-issue pass fits in memory. Call :meth:`finish` after the last document:
    reference dates (version releases, sprint ends) are complete only then.
    """

    field_ids: Mapping[str, FieldIds]
    refs: ReferenceDates = field(default_factory=ReferenceDates)
    n_issues: dict[tuple[str, str], int] = field(default_factory=lambda: defaultdict(int))
    n_completed: dict[tuple[str, str], int] = field(default_factory=lambda: defaultdict(int))
    kept: list[IssueFacts] = field(default_factory=list)
    n_skipped: int = 0  # documents without project or creation time

    def add(self, doc: Mapping, repo: str) -> None:
        """Process one decoded issue document from repository ``repo``."""
        fa = extract_issue_facts(doc, repo, self.field_ids.get(repo, FieldIds()), self.refs)
        if fa is None:
            self.n_skipped += 1
            return
        k = (repo, fa.project)
        self.n_issues[k] += 1
        if fa.completed:
            self.n_completed[k] += 1
            if fa.deadlines:
                self.kept.append(fa)

    def finish(
        self,
        sources: Sequence[str] = DEADLINE_SOURCES,
        tolerances: Sequence[int] = LATE_TOLERANCE_DAYS,
    ) -> list[ProjectFeasibility]:
        """Compute :class:`ProjectFeasibility` for every (repo, project, source) with labels."""
        labelled: dict[tuple[str, str, str], list[LabelledIssue]] = defaultdict(list)
        for fa in self.kept:
            for s in sources:
                li = label_issue(fa, s, self.refs)
                if li is not None:
                    labelled[(fa.repo, fa.project, s)].append(li)
        out = []
        for (repo, project, _source), items in labelled.items():
            k = (repo, project)
            p = project_feasibility(items, self.n_issues[k], self.n_completed[k], tolerances)
            if p is not None:
                out.append(p)
        out.sort(key=lambda p: (-p.n_labelled, p.repo, p.project, p.source))
        return out


def load_field_ids(field_information: Mapping[str, Sequence[Mapping]]) -> dict[str, FieldIds]:
    """Build per-repository :class:`FieldIds` from ``jira_field_information.json`` content.

    Sprint fields are recognised by their schema type (``gh-sprint``) and Target end by its
    Advanced Roadmaps type (``jpo-custom-field-baseline-end``), not by display name. Story points
    have a generic number type, so they are matched by name ("Story Points").
    """
    out = {}
    for repo, fields in field_information.items():
        sprint, target_end, story_points = [], [], []
        sprint_names, te_names = {"Sprint"}, {"Target end"}
        for f in fields:
            custom = (f.get("schema") or {}).get("custom") or ""
            if custom.endswith(":gh-sprint"):
                sprint.append(f["id"])
                sprint_names.add(f.get("name") or "Sprint")
            elif custom.endswith(":jpo-custom-field-baseline-end"):
                target_end.append(f["id"])
                te_names.add(f.get("name") or "Target end")
            elif (f.get("name") or "").strip().lower() == "story points":
                story_points.append(f["id"])
        out[repo] = FieldIds(
            sprint=tuple(sprint),
            target_end=tuple(target_end),
            story_points=tuple(story_points),
            sprint_names=tuple(sorted(sprint_names)),
            target_end_names=tuple(sorted(te_names)),
        )
    return out
