"""Turn one raw Jira issue document into clean, typed records (pure; no database access).

Each raw issue becomes:

- one ``issues`` record: identity, type, timestamps, people (anonymised ids) and the issue's
  *final* state as crawled in January 2022;
- many ``issue_changes`` records: one per changelog item, timestamped — the only source of an
  issue's state at an earlier time, so every snapshot feature must be built from these;
- many ``comments`` records: timestamps, author id and body length (no text);
- ``versions`` records: every fix/affects version the issue mentions, with its final
  release date (unsafe as a feature — see ADR 0003).

Field names and types match the JSON Schemas in ``schedule_guard.db.schemas``.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from schedule_guard.ingest.feasibility import FieldIds, parse_jira_date, parse_jira_datetime

#: Changelog fields holding free text: only their lengths are kept (size + no text needed).
TEXT_FIELDS: frozenset[str] = frozenset(
    {"description", "summary", "environment", "Comment", "Release Note", "Steps to Reproduce"}
)

_ANON = re.compile(r"<<\|author_key\|([0-9a-f-]{36})\|>>")


def anon_id(person: Mapping | None) -> str | None:
    """The dataset's anonymised UUID for a person object (``key``), or None.

    The dataset replaces names with UUID4 masks (``<<|author_key|<uuid>|>>``); only the UUID is
    kept, so the same person can be counted without any personal information.
    """
    if not person:
        return None
    m = _ANON.search(str(person.get("key") or ""))
    return m.group(1) if m else None


def to_utc(dt: datetime | None) -> datetime | None:
    """Convert an aware datetime to naive UTC (how PyMongo stores and returns BSON dates)."""
    return dt.astimezone(UTC).replace(tzinfo=None) if dt else None


def make_issue_id(repo: str, jira_id: str) -> str:
    """Stable issue id: repository + Jira's numeric id (keys change when issues move)."""
    return f"{repo}:{jira_id}"


def _name(obj: Mapping | None) -> str | None:
    return (obj or {}).get("name") or None


def _length(text: Any) -> int:
    return len(text) if isinstance(text, str) else 0


@dataclass
class Normalised:
    """All clean records produced from one raw issue, plus data-quality notes."""

    issue: dict[str, Any] | None
    changes: list[dict[str, Any]] = field(default_factory=list)
    comments: list[dict[str, Any]] = field(default_factory=list)
    versions: list[dict[str, Any]] = field(default_factory=list)
    #: Reason code if the issue is excluded by cleaning (``issue`` is then None).
    excluded: str | None = None


def normalise_issue(doc: Mapping, repo: str, field_ids: FieldIds) -> Normalised:
    """Normalise one raw issue. Pure: same input, same output.

    Exclusion reasons (see ``schedule_guard.clean.exclusions``):
    ``missing_id``, ``missing_created``, ``resolved_before_created``.
    """
    f = doc.get("fields") or {}
    jira_id = str(doc.get("id") or "")
    if not jira_id:
        return Normalised(None, excluded="missing_id")
    created_aware = parse_jira_datetime(f.get("created"))
    if created_aware is None:
        return Normalised(None, excluded="missing_created")
    resolved_aware = parse_jira_datetime(f.get("resolutiondate"))
    if resolved_aware is not None and resolved_aware < created_aware:
        return Normalised(None, excluded="resolved_before_created")

    issue_id = make_issue_id(repo, jira_id)
    project = (f.get("project") or {}).get("key")
    created = to_utc(created_aware)

    versions = []
    fix_ids, affects_ids = [], []
    for kind, ids in (("fixVersions", fix_ids), ("versions", affects_ids)):
        for v in f.get(kind) or []:
            if v.get("id") is None:
                continue
            vid = str(v["id"])
            ids.append(vid)
            rd = parse_jira_date(v.get("releaseDate"))
            versions.append(
                {
                    "_id": f"{repo}:{vid}",
                    "repo": repo,
                    "project": project,
                    "version_id": vid,
                    "name": str(v.get("name") or ""),
                    "release_date": datetime(rd.year, rd.month, rd.day) if rd else None,
                    "released": bool(v.get("released")),
                    "archived": bool(v.get("archived")),
                }
            )

    sprint_ids: list[str] = []
    for fid in field_ids.sprint:
        for sv in f.get(fid) or []:
            m = re.search(r"[\[,]id=(\d+)", sv) if isinstance(sv, str) else None
            sid = m.group(1) if m else (sv.get("id") if isinstance(sv, Mapping) else None)
            if sid is not None:
                sprint_ids.append(str(sid))

    changelog = doc.get("changelog") or {}
    histories = changelog.get("histories") or []
    changes = []
    n_before_created = 0
    for h in histories:
        at_aware = parse_jira_datetime(h.get("created"))
        if at_aware is None:
            continue
        if at_aware < created_aware:
            n_before_created += 1
        author = anon_id(h.get("author"))
        for seq, it in enumerate(h.get("items") or []):
            fld = str(it.get("field") or "")
            text = fld in TEXT_FIELDS
            changes.append(
                {
                    "issue_id": issue_id,
                    "project": project,
                    "at": to_utc(at_aware),
                    "history_id": str(h.get("id") or ""),
                    "seq": seq,
                    "author_id": author,
                    "field": fld,
                    "field_type": str(it.get("fieldtype") or ""),
                    "from": None if text else _str_or_none(it.get("from")),
                    "from_string": None if text else _str_or_none(it.get("fromString")),
                    "to": None if text else _str_or_none(it.get("to")),
                    "to_string": None if text else _str_or_none(it.get("toString")),
                    "from_length": _length(it.get("fromString")) if text else None,
                    "to_length": _length(it.get("toString")) if text else None,
                }
            )

    comments = []
    for c in f.get("comments") or f.get("comment", {}).get("comments") or []:
        c_created = parse_jira_datetime(c.get("created"))
        if c_created is None:
            continue
        comments.append(
            {
                "issue_id": issue_id,
                "project": project,
                "comment_id": str(c.get("id") or ""),
                "created": to_utc(c_created),
                "updated": to_utc(parse_jira_datetime(c.get("updated"))),
                "author_id": anon_id(c.get("author")),
                "body_length": _length(c.get("body")),
            }
        )

    story_points = None
    for fid in field_ids.story_points:
        v = f.get(fid)
        if isinstance(v, int | float) and not isinstance(v, bool):
            story_points = float(v)
            break
    estimate = f.get("timeoriginalestimate")

    total = changelog.get("total")
    issue = {
        "_id": issue_id,
        "issue_id": issue_id,
        "repo": repo,
        "project": project,
        "key": str(doc.get("key") or ""),
        "jira_id": jira_id,
        "issue_type": _name(f.get("issuetype")),
        "is_subtask": bool((f.get("issuetype") or {}).get("subtask")),
        "parent_jira_id": str((f.get("parent") or {}).get("id")) if f.get("parent") else None,
        "priority": _name(f.get("priority")),
        "status": _name(f.get("status")),
        "status_category": _name((f.get("status") or {}).get("statusCategory")),
        "resolution": _name(f.get("resolution")),
        "created": created,
        "updated": to_utc(parse_jira_datetime(f.get("updated"))),
        "resolved": to_utc(resolved_aware),
        "reporter_id": anon_id(f.get("reporter")),
        "creator_id": anon_id(f.get("creator")),
        "assignee_id": anon_id(f.get("assignee")),
        "components": sorted({str(c.get("name")) for c in f.get("components") or []}),
        "labels": sorted({str(x) for x in f.get("labels") or []}),
        "fix_version_ids": fix_ids,
        "affects_version_ids": affects_ids,
        "sprint_ids": sprint_ids,
        "story_points": story_points,
        "time_original_estimate_s": int(estimate) if isinstance(estimate, int) else None,
        "summary_length": _length(f.get("summary")),
        "description_length": _length(f.get("description")),
        "n_changes": len(changes),
        "n_comments": len(comments),
        "changelog_total": int(total) if isinstance(total, int) else len(histories),
        "changelog_complete": not isinstance(total, int) or total <= len(histories),
        "n_histories_before_created": n_before_created,
    }
    return Normalised(issue, changes, comments, versions)


def _str_or_none(v: Any) -> str | None:
    return None if v is None else str(v)
