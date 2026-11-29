"""Unit tests for schedule_guard.clean.normalise (pure, no database)."""

from datetime import datetime

from schedule_guard.clean.normalise import anon_id, make_issue_id, normalise_issue, to_utc
from schedule_guard.ingest.feasibility import FieldIds, parse_jira_datetime

FIDS = FieldIds(sprint=("customfield_1",), story_points=("customfield_2",))
UUID = "39b9265f-7c99-423c-952e-cf702d150ef9"


def person(uuid: str = UUID) -> dict:
    return {"name": "<<|author_name|aaaa|>>", "key": f"<<|author_key|{uuid}|>>"}


def raw(**fields) -> dict:
    base = {
        "project": {"key": "P"},
        "issuetype": {"name": "Bug", "subtask": False},
        "status": {"name": "Closed", "statusCategory": {"name": "Done"}},
        "priority": {"name": "Major"},
        "resolution": {"name": "Done"},
        "created": "2020-01-01T10:00:00.000+0200",
        "updated": "2020-02-02T10:00:00.000+0000",
        "resolutiondate": "2020-02-01T10:00:00.000+0000",
        "reporter": person(),
        "assignee": None,
        "summary": "Short",
        "description": "Longer description",
        "fixVersions": [{"id": "10", "name": "1.0", "releaseDate": "2020-03-01", "released": True}],
        "versions": [{"id": "9", "name": "0.9"}],
        "components": [{"name": "core"}, {"name": "api"}],
        "labels": ["x"],
        "customfield_1": ["s[id=5,endDate=2020-01-20T00:00:00.000Z]"],
        "customfield_2": 3.0,
        "timeoriginalestimate": 3600,
        "comments": [
            {
                "id": "c1",
                "created": "2020-01-02T00:00:00.000+0000",
                "author": person(),
                "body": "hello",
            }  # fmt: skip
        ],
    }
    base.update(fields)
    return {
        "id": "123",
        "key": "P-1",
        "fields": base,
        "changelog": {
            "total": 1,
            "histories": [
                {
                    "id": "h1",
                    "created": "2020-01-05T00:00:00.000+0000",
                    "author": person(),
                    "items": [
                        {
                            "field": "status",
                            "fieldtype": "jira",
                            "from": "1",
                            "fromString": "Open",
                            "to": "3",
                            "toString": "In Progress",
                        },  # fmt: skip
                        {
                            "field": "description",
                            "fieldtype": "jira",
                            "fromString": "a",
                            "toString": "abcd",
                        },  # fmt: skip
                    ],
                }
            ],
        },
    }


def test_identity_and_utc_timestamps() -> None:
    n = normalise_issue(raw(), "R", FIDS)
    i = n.issue
    assert i["_id"] == i["issue_id"] == make_issue_id("R", "123") == "R:123"
    assert i["created"] == datetime(2020, 1, 1, 8, 0)  # +0200 converted to naive UTC
    assert i["resolved"] == datetime(2020, 2, 1, 10, 0)
    assert i["created"].tzinfo is None


def test_people_are_anonymised_ids_only() -> None:
    i = normalise_issue(raw(), "R", FIDS).issue
    assert i["reporter_id"] == UUID
    assert i["assignee_id"] is None
    assert anon_id({"key": "plain-name"}) is None  # never falls back to a raw name


def test_final_state_fields() -> None:
    i = normalise_issue(raw(), "R", FIDS).issue
    assert (i["issue_type"], i["status"], i["status_category"]) == ("Bug", "Closed", "Done")
    assert i["components"] == ["api", "core"]
    assert i["fix_version_ids"] == ["10"] and i["affects_version_ids"] == ["9"]
    assert i["sprint_ids"] == ["5"]
    assert i["story_points"] == 3.0 and i["time_original_estimate_s"] == 3600
    assert (i["summary_length"], i["description_length"]) == (5, 18)


def test_changes_keep_values_but_only_lengths_of_text() -> None:
    n = normalise_issue(raw(), "R", FIDS)
    status, desc = n.changes
    assert (status["field"], status["from_string"], status["to_string"]) == (
        "status", "Open", "In Progress",
    )  # fmt: skip
    assert status["at"] == datetime(2020, 1, 5) and status["author_id"] == UUID
    assert desc["to_string"] is None and desc["from_string"] is None
    assert (desc["from_length"], desc["to_length"]) == (1, 4)
    assert [c["seq"] for c in n.changes] == [0, 1]


def test_comments_have_length_not_text() -> None:
    (c,) = normalise_issue(raw(), "R", FIDS).comments
    assert c["body_length"] == 5 and "body" not in c
    assert c["author_id"] == UUID


def test_versions_carry_release_dates() -> None:
    v = {x["version_id"]: x for x in normalise_issue(raw(), "R", FIDS).versions}
    assert v["10"]["release_date"] == datetime(2020, 3, 1) and v["10"]["released"] is True
    assert v["9"]["release_date"] is None and v["10"]["_id"] == "R:10"


def test_changelog_completeness_flag() -> None:
    doc = raw()
    doc["changelog"]["total"] = 150  # API said 150 histories but only 1 is present
    assert normalise_issue(doc, "R", FIDS).issue["changelog_complete"] is False
    assert normalise_issue(raw(), "R", FIDS).issue["changelog_complete"] is True


def test_history_before_creation_is_counted() -> None:
    doc = raw()
    doc["changelog"]["histories"][0]["created"] = "2019-12-31T00:00:00.000+0000"
    assert normalise_issue(doc, "R", FIDS).issue["n_histories_before_created"] == 1


def test_exclusions() -> None:
    assert normalise_issue({**raw(), "id": None}, "R", FIDS).excluded == "missing_id"
    assert normalise_issue(raw(created=None), "R", FIDS).excluded == "missing_created"
    bad = raw(resolutiondate="2019-01-01T00:00:00.000+0000")
    n = normalise_issue(bad, "R", FIDS)
    assert n.excluded == "resolved_before_created" and n.issue is None


def test_to_utc_none() -> None:
    assert to_utc(None) is None
    assert to_utc(parse_jira_datetime("2020-01-01T00:00:00.000+0000")) == datetime(2020, 1, 1)
