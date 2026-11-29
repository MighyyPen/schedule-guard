"""Integration: the label stage stores labels and exclusions that reconcile with clean issues."""

from datetime import datetime

from schedule_guard.clean.report import exclusion_rows
from schedule_guard.db.schemas import ensure_collections
from schedule_guard.labels.labeller import label_projects


def _issue(n: int, **kw) -> dict:
    base = {
        "_id": f"R:{n}", "issue_id": f"R:{n}", "repo": "R", "project": "P", "key": f"P-{n}",
        "jira_id": str(n), "issue_type": "Bug", "is_subtask": False, "parent_jira_id": None,
        "priority": None, "status": "Closed", "status_category": "Done", "resolution": "Done",
        "created": datetime(2020, 1, 1), "updated": None, "resolved": datetime(2020, 2, 1),
        "reporter_id": None, "creator_id": None, "assignee_id": None, "components": [],
        "labels": [], "fix_version_ids": ["10"], "affects_version_ids": [], "sprint_ids": [],
        "story_points": None, "time_original_estimate_s": None, "summary_length": 1,
        "description_length": 1, "n_changes": 0, "n_comments": 0, "changelog_total": 0,
        "changelog_complete": True, "n_histories_before_created": 0,
    }  # fmt: skip
    return {**base, **kw}


def test_label_stage_reconciles(test_db) -> None:
    ensure_collections(test_db)
    test_db.versions.insert_one({"_id": "R:10", "repo": "R", "project": "P", "version_id": "10",
                                 "name": "1.0", "release_date": datetime(2020, 1, 15),
                                 "released": True, "archived": False})  # fmt: skip
    issues = [
        _issue(1),  # late: resolved 2020-02-01 after the 2020-01-15 release
        _issue(2, resolved=datetime(2020, 1, 10)),  # on time
        _issue(3, resolved=None, resolution=None),  # unresolved
        _issue(4, fix_version_ids=[]),  # no fix version
    ]
    test_db.issues.insert_many(issues)
    test_db.raw_issues.insert_many(
        [
            {"_id": i["_id"], "issue_id": i["_id"], "repo": "R", "project": "P", "doc": {}}
            for i in issues
        ]  # fmt: skip
    )
    r = label_projects(test_db, [("R", "P")], run_id="t")
    assert r.labelled["P"] == 2 and r.late[("P", 0)] == 1
    assert test_db.labels.count_documents({}) == 2
    assert test_db.labels.find_one({"_id": "R:1"})["late_0d"] is True
    assert {e["reason"] for e in test_db.exclusions.find()} == {"unresolved", "no_fix_version"}

    rows = exclusion_rows(test_db, ["P"], stages=("import", "clean", "label"))
    assert rows[-1]["step"] == "labels stored" and rows[-1]["n_after"] == 2

    label_projects(test_db, [("R", "P")], run_id="t2")  # re-run replaces, never duplicates
    assert test_db.labels.count_documents({}) == 2 and test_db.exclusions.count_documents({}) == 2
