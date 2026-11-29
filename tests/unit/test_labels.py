"""Unit tests for schedule_guard.labels.late (the late label, ADR 0003)."""

from datetime import datetime, timedelta

import pytest

from schedule_guard.labels.late import LABEL_VERSION, Label, first_fix_versions, label_issue

CREATED = datetime(2020, 1, 1, 12)
RELEASES = {"10": datetime(2020, 3, 1), "11": datetime(2020, 4, 1), "12": datetime(2020, 2, 1)}


def issue(resolved=datetime(2020, 2, 20, 12), resolution="Done", fix=("10",)) -> dict:
    return {
        "issue_id": "R:1",
        "project": "P",
        "created": CREATED,
        "resolved": resolved,
        "resolution": resolution,
        "fix_version_ids": list(fix),
    }


def fv(at: datetime, to: str | None = None, frm: str | None = None, hid: str = "1", seq=0):
    return {"field": "Fix Version", "at": at, "to": to, "from": frm, "history_id": hid, "seq": seq}


# ---- first_fix_versions ----------------------------------------------------------------


def test_versions_present_at_creation() -> None:
    assert first_fix_versions(["10"], [], CREATED) == (CREATED, ("10",))


def test_version_added_later() -> None:
    t = datetime(2020, 1, 5)
    assert first_fix_versions(["10"], [fv(t, to="10")], CREATED) == (t, ("10",))


def test_moved_to_a_later_version_keeps_the_first() -> None:
    t1, t2 = datetime(2020, 1, 5), datetime(2020, 2, 10)
    changes = [fv(t2, frm="10", hid="2"), fv(t2, to="11", hid="2", seq=1), fv(t1, to="10")]
    assert first_fix_versions(["11"], changes, CREATED) == (t1, ("10",))


def test_removed_everywhere_still_counts_as_first_assignment() -> None:
    t1, t2 = datetime(2020, 1, 5), datetime(2020, 1, 6)
    assert first_fix_versions([], [fv(t1, to="10"), fv(t2, frm="10")], CREATED) == (t1, ("10",))


def test_same_timestamp_ordered_by_numeric_history_id() -> None:
    t = datetime(2020, 1, 5)
    # history 9 added "10" and history 10 swapped it for "11" at the same second; a text sort
    # would put "10" before "9" and get the order wrong.
    changes = [fv(t, frm="10", hid="10"), fv(t, to="11", hid="10", seq=1), fv(t, to="10", hid="9")]
    assert first_fix_versions(["11"], changes, CREATED) == (t, ("10",))


def test_no_fix_version_ever() -> None:
    assert first_fix_versions([], [], CREATED) is None


def test_ignores_other_fields() -> None:
    other = {"field": "Version", "at": datetime(2020, 1, 5), "to": "10", "from": None}
    assert first_fix_versions([], [other], CREATED) is None


# ---- label_issue: exclusions ------------------------------------------------------------


@pytest.mark.parametrize(
    ("kwargs", "changes", "reason"),
    [
        ({"resolved": None}, [], "unresolved"),
        ({"resolution": "Duplicate"}, [], "not_completed"),
        ({"resolution": "Won't Fix"}, [], "not_completed"),
        ({"fix": ()}, [], "no_fix_version"),
        (
            {"fix": ("10",)},
            [fv(datetime(2020, 2, 20, 12), to="10")],
            "fix_version_set_at_or_after_resolution",
        ),  # fmt: skip
        ({"fix": ("99",)}, [], "fix_version_without_release_date"),
        (
            {"fix": ("12",), "resolved": datetime(2020, 2, 25)},
            [fv(datetime(2020, 2, 2, 0, 0), to="12")],
            "fix_version_set_after_release",
        ),  # fmt: skip
    ],
)
def test_exclusion_reasons(kwargs: dict, changes: list, reason: str) -> None:
    assert label_issue(issue(**kwargs), changes, RELEASES) == reason


# ---- label_issue: eligible ----------------------------------------------------------------


def test_on_time_issue() -> None:
    lab = label_issue(issue(), [], RELEASES)
    assert isinstance(lab, Label)
    assert lab.deadline == datetime(2020, 3, 2)  # end of the 2020-03-01 release day
    assert lab.deadline_set_at == CREATED and lab.deadline_version_id == "10"
    assert lab.days_late == pytest.approx(-10.5)
    assert lab.late == {0: False, 1: False, 7: False}


@pytest.mark.parametrize(
    ("after_deadline", "expected"),
    [
        (timedelta(0), {0: False, 1: False, 7: False}),  # exactly at the deadline: on time
        (timedelta(seconds=1), {0: True, 1: False, 7: False}),
        (timedelta(days=1), {0: True, 1: False, 7: False}),  # exactly 1 day: not late at 1d
        (timedelta(days=1, seconds=1), {0: True, 1: True, 7: False}),
        (timedelta(days=7), {0: True, 1: True, 7: False}),
        (timedelta(days=7, seconds=1), {0: True, 1: True, 7: True}),
    ],
)
def test_tolerance_boundaries_are_strict(after_deadline: timedelta, expected: dict) -> None:
    lab = label_issue(issue(resolved=datetime(2020, 3, 2) + after_deadline), [], RELEASES)
    assert lab.late == expected


def test_earliest_released_version_in_first_set_is_the_deadline() -> None:
    lab = label_issue(issue(fix=("11", "10"), resolved=datetime(2020, 3, 10)), [], RELEASES)
    assert lab.deadline_version_id == "10" and lab.first_fix_version_ids == ("10", "11")
    assert lab.late[0] is True


def test_undated_version_in_first_set_is_ignored_when_another_is_dated() -> None:
    lab = label_issue(issue(fix=("99", "11"), resolved=datetime(2020, 3, 10)), [], RELEASES)
    assert lab.deadline_version_id == "11" and lab.late[0] is False


def test_slipped_issue_is_late_against_its_first_version() -> None:
    t1, t2 = datetime(2020, 1, 5), datetime(2020, 2, 25)
    changes = [fv(t1, to="10"), fv(t2, frm="10", hid="2"), fv(t2, to="11", hid="2", seq=1)]
    lab = label_issue(issue(fix=("11",), resolved=datetime(2020, 3, 20)), changes, RELEASES)
    assert lab.deadline_version_id == "10" and lab.deadline_set_at == t1
    assert lab.late == {0: True, 1: True, 7: True}


def test_record_matches_labels_schema_fields() -> None:
    rec = label_issue(issue(), [], RELEASES).to_record()
    assert rec["_id"] == rec["issue_id"] == "R:1"
    assert rec["label_version"] == LABEL_VERSION
    assert {"late_0d", "late_1d", "late_7d"} <= set(rec)
    assert isinstance(rec["days_late"], float)
