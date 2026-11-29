"""Unit tests for schedule_guard.ingest.feasibility on hand-built Jira issue documents."""

from datetime import UTC, date, datetime, timedelta

import pytest

from schedule_guard.ingest.feasibility import (
    Criteria,
    FeasibilityAccumulator,
    FieldIds,
    ReferenceDates,
    extract_issue_facts,
    is_completed,
    is_late,
    label_issue,
    load_field_ids,
    parse_jira_date,
    parse_jira_datetime,
    parse_sprint,
    qualifies,
)

FIDS = FieldIds(sprint=("customfield_1",), target_end=("customfield_2",))


def ts(day: str, hour: int = 12) -> str:
    return f"{day}T{hour:02d}:00:00.000+0000"


def issue(
    key: str = "P-1",
    created: str = "2020-01-01",
    resolved: str | None = "2020-02-01",
    resolution: str | None = "Fixed",
    duedate: str | None = None,
    fix_versions: list[dict] | None = None,
    sprints: list | None = None,
    histories: list[dict] | None = None,
    project: str = "P",
) -> dict:
    return {
        "key": key,
        "fields": {
            "project": {"key": project},
            "created": ts(created),
            "resolutiondate": ts(resolved) if resolved else None,
            "resolution": {"name": resolution} if resolution else None,
            "duedate": duedate,
            "fixVersions": fix_versions or [],
            "customfield_1": sprints,
        },
        "changelog": {"histories": histories or []},
    }


def hist(day: str, *items: dict, hour: int = 12) -> dict:
    return {"created": ts(day, hour), "items": list(items)}


# ---- parsing --------------------------------------------------------------------------


def test_parse_jira_datetime_formats() -> None:
    assert parse_jira_datetime("2021-02-26T17:01:01.000+0000") == datetime(
        2021, 2, 26, 17, 1, 1, tzinfo=UTC
    )
    assert parse_jira_datetime("2022-01-04T10:58:23.000+0200").utcoffset() == timedelta(hours=2)
    assert parse_jira_datetime("2019-05-02T10:00:00.000Z") == datetime(2019, 5, 2, 10, tzinfo=UTC)
    assert parse_jira_datetime(None) is None
    assert parse_jira_datetime("garbage") is None
    assert parse_jira_datetime("2019-05-02T10:00:00") is None  # naive: refuse


def test_parse_jira_date() -> None:
    assert parse_jira_date("2019-05-02") == date(2019, 5, 2)
    assert parse_jira_date("2019-05-02 00:00:00.0") == date(2019, 5, 2)
    assert parse_jira_date("") is None


def test_parse_sprint_string_and_dict() -> None:
    s = (
        "com.atlassian.greenhopper.service.sprint.Sprint@1f[id=42,rapidViewId=3,state=CLOSED,"
        "name=Sprint, with comma,startDate=2020-01-01T09:00:00.000Z,"
        "endDate=2020-01-15T09:00:00.000Z,completeDate=<null>,sequence=42]"
    )
    assert parse_sprint(s) == ("42", datetime(2020, 1, 15, 9, tzinfo=UTC))
    assert parse_sprint({"id": 7, "endDate": "2020-01-15T09:00:00.000Z"})[0] == "7"
    assert parse_sprint("[id=9,endDate=<null>]") == ("9", None)
    assert parse_sprint(12) is None


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Fixed", True),
        ("Done", True),
        ("Resolved", True),
        ("Duplicate", False),
        ("Won't Fix", False),
        ("Cannot Reproduce", False),
        (None, False),
    ],
)
def test_is_completed(name: str | None, expected: bool) -> None:
    assert is_completed(name) is expected


def test_is_late_is_strict() -> None:
    assert not is_late(0.0, 0)
    assert is_late(0.01, 0)
    assert not is_late(1.0, 1)
    assert is_late(7.5, 7)


# ---- deadline reconstruction ----------------------------------------------------------


def test_due_date_set_at_creation() -> None:
    refs = ReferenceDates()
    fa = extract_issue_facts(issue(duedate="2020-01-20"), "R", FIDS, refs)
    assert fa.deadlines["due"].value == date(2020, 1, 20)
    assert fa.deadlines["due"].set_at == parse_jira_datetime(ts("2020-01-01"))
    li = label_issue(fa, "due", refs)
    # resolved 2020-02-01 12:00, deadline end of 2020-01-20 -> 11.5 days late
    assert li.days_late == pytest.approx(11.5)


def test_due_date_uses_first_value_not_final() -> None:
    h = [hist("2020-01-05", {"field": "duedate", "from": "2020-01-10", "to": "2020-03-01"})]
    fa = extract_issue_facts(issue(duedate="2020-03-01", histories=h), "R", FIDS, ReferenceDates())
    assert fa.deadlines["due"].value == date(2020, 1, 10)


def test_due_date_added_later_records_set_time() -> None:
    h = [hist("2020-01-10", {"field": "duedate", "from": None, "to": "2020-01-25"})]
    fa = extract_issue_facts(issue(duedate="2020-01-25", histories=h), "R", FIDS, ReferenceDates())
    assert fa.deadlines["due"].set_at == parse_jira_datetime(ts("2020-01-10"))


def test_fix_version_first_assignment_and_release_lookup() -> None:
    refs = ReferenceDates()
    h = [
        hist("2020-01-03", {"field": "Fix Version", "from": None, "to": "10"}),
        hist(
            "2020-01-20",
            {"field": "Fix Version", "from": "10", "to": None},
            {"field": "Fix Version", "from": None, "to": "11"},
        ),
    ]
    doc = issue(fix_versions=[{"id": "11", "releaseDate": "2020-03-01"}], histories=h)
    fa = extract_issue_facts(doc, "R", FIDS, refs)
    assert fa.deadlines["fix_version"].refs == ("10",)
    # version 10's release date is only known from another issue
    extract_issue_facts(
        issue(key="P-2", fix_versions=[{"id": "10", "releaseDate": "2020-01-15"}]), "R", FIDS, refs
    )
    li = label_issue(fa, "fix_version", refs)
    assert li.days_late == pytest.approx(16.5)  # 2020-02-01 12:00 vs end of 2020-01-15


def test_fix_version_without_release_date_is_unusable() -> None:
    refs = ReferenceDates()
    fa = extract_issue_facts(issue(fix_versions=[{"id": "5"}]), "R", FIDS, refs)
    assert label_issue(fa, "fix_version", refs) is None


def test_sprint_first_set_from_changelog() -> None:
    refs = ReferenceDates()
    sprint = "x[id=2,endDate=2020-01-14T09:00:00.000Z]"
    h = [hist("2020-01-02", {"field": "Sprint", "from": "", "to": "2"})]
    fa = extract_issue_facts(issue(sprints=[sprint], histories=h), "R", FIDS, refs)
    assert fa.deadlines["sprint"].refs == ("2",)
    assert label_issue(fa, "sprint", refs).days_late > 17


def test_unresolved_or_not_completed_is_not_labelled() -> None:
    refs = ReferenceDates()
    for doc in (
        issue(resolved=None, resolution=None, duedate="2020-01-20"),
        issue(resolution="Duplicate", duedate="2020-01-20"),
    ):
        fa = extract_issue_facts(doc, "R", FIDS, refs)
        assert label_issue(fa, "due", refs) is None


# ---- accumulator + criteria -----------------------------------------------------------


def test_accumulator_counts_and_keeps_only_candidates() -> None:
    acc = FeasibilityAccumulator(field_ids={"R": FIDS})
    acc.add(issue(key="P-1", duedate="2020-01-20"), "R")  # late
    acc.add(issue(key="P-2", duedate="2020-03-20"), "R")  # on time
    acc.add(issue(key="P-3"), "R")  # completed, no deadline: counted, not kept
    acc.add(issue(key="P-4", resolved=None, resolution=None), "R")
    acc.add({"fields": {}}, "R")
    (p,) = acc.finish(sources=("due",))
    assert (p.n_issues, p.n_completed, p.n_labelled) == (4, 3, 2)
    assert p.coverage == pytest.approx(2 / 3)
    assert p.late_rate == {0: 0.5, 1: 0.5, 7: 0.5}
    assert len(acc.kept) == 2 and acc.n_skipped == 1


def test_qualifies_reports_each_failed_criterion() -> None:
    acc = FeasibilityAccumulator(field_ids={"R": FIDS})
    acc.add(issue(duedate="2020-01-20"), "R")
    (p,) = acc.finish(sources=("due",))
    fails = qualifies(p, Criteria(min_labelled=10, min_span_years=1.0))
    assert "labelled<10" in fails
    assert "span<1.0y" in fails
    assert any(f.startswith("minority<") for f in fails)


def test_load_field_ids_uses_schema_types() -> None:
    info = {
        "R": [
            {
                "id": "customfield_9",
                "name": "Sprint",
                "schema": {"custom": "com.pyxis.greenhopper.jira:gh-sprint"},
            },
            {
                "id": "customfield_8",
                "name": "Target end",
                "schema": {"custom": "com.atlassian.jpo:jpo-custom-field-baseline-end"},
            },
            {"id": "duedate", "name": "Due Date", "schema": {"system": "duedate"}},
        ]
    }
    f = load_field_ids(info)["R"]
    assert f.sprint == ("customfield_9",) and f.target_end == ("customfield_8",)
