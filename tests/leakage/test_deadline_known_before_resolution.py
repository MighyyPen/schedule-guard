"""Leakage: a deadline counts only if it was known before the issue was resolved.

A deadline set (or a fix version / sprint assigned) at or after resolution reflects hindsight
bookkeeping, not a plan, and would leak the outcome into the label.
"""

import pytest

from schedule_guard.ingest.feasibility import (
    DEADLINE_SOURCES,
    FieldIds,
    ReferenceDates,
    extract_issue_facts,
    label_issue,
)

FIDS = FieldIds(sprint=("customfield_1",))


def _doc(histories: list[dict], **fields: object) -> dict:
    base = {
        "project": {"key": "P"},
        "created": "2020-01-01T12:00:00.000+0000",
        "resolutiondate": "2020-02-01T12:00:00.000+0000",
        "resolution": {"name": "Fixed"},
    }
    return {"key": "P-1", "fields": {**base, **fields}, "changelog": {"histories": histories}}


def _at(when: str, *items: dict) -> dict:
    return {"created": when, "items": list(items)}


RESOLVED = "2020-02-01T12:00:00.000+0000"
AFTER = "2020-02-03T12:00:00.000+0000"


@pytest.mark.parametrize("when", [RESOLVED, AFTER])
def test_due_date_set_at_or_after_resolution_is_ignored(when: str) -> None:
    doc = _doc(
        [_at(when, {"field": "duedate", "from": None, "to": "2020-01-15"})], duedate="2020-01-15"
    )
    refs = ReferenceDates()
    assert label_issue(extract_issue_facts(doc, "R", FIDS, refs), "due", refs) is None


@pytest.mark.parametrize("when", [RESOLVED, AFTER])
def test_fix_version_assigned_at_or_after_resolution_is_ignored(when: str) -> None:
    doc = _doc(
        [_at(when, {"field": "Fix Version", "from": None, "to": "10"})],
        fixVersions=[{"id": "10", "releaseDate": "2020-03-01"}],
    )
    refs = ReferenceDates()
    assert label_issue(extract_issue_facts(doc, "R", FIDS, refs), "fix_version", refs) is None


def test_fix_version_assigned_after_its_release_is_ignored() -> None:
    doc = _doc(
        [_at("2020-01-20T12:00:00.000+0000", {"field": "Fix Version", "from": None, "to": "10"})],
        fixVersions=[{"id": "10", "releaseDate": "2020-01-10"}],
    )
    refs = ReferenceDates()
    assert label_issue(extract_issue_facts(doc, "R", FIDS, refs), "fix_version", refs) is None


def test_sprint_assigned_after_resolution_is_ignored() -> None:
    doc = _doc(
        [_at(AFTER, {"field": "Sprint", "from": "", "to": "3"})],
        customfield_1=["x[id=3,endDate=2020-03-01T00:00:00.000Z]"],
    )
    refs = ReferenceDates()
    assert label_issue(extract_issue_facts(doc, "R", FIDS, refs), "sprint", refs) is None


@pytest.mark.parametrize("source", DEADLINE_SOURCES)
def test_no_source_labels_an_issue_without_a_prior_deadline(source: str) -> None:
    refs = ReferenceDates()
    assert label_issue(extract_issue_facts(_doc([]), "R", FIDS, refs), source, refs) is None
