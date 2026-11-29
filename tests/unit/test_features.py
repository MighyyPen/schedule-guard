"""Unit tests: value-at-time reconstruction and hand-checked feature values."""

import math
from datetime import datetime, timedelta

import pytest

from schedule_guard.features.build import build_features, features_for, snapshots_from_labels
from schedule_guard.features.context import Snapshot, build_context, resolution_periods
from schedule_guard.features.history import (
    delta_set_at,
    full_set_at,
    intervals,
    person_id,
    scalar_at,
)
from schedule_guard.features.registry import FEATURE_NAMES, FEATURES

D = datetime(2020, 1, 1)


def day(n: float) -> datetime:
    return D + timedelta(days=n)


def ch(n: float, field: str, frm=None, to=None, hid="1", **kw) -> dict:
    return {
        "issue_id": kw.pop("iid", "S:1"),
        "at": day(n),
        "field": field,
        "from": frm,
        "to": to,
        "history_id": hid,
        "seq": 0,
        "author_id": kw.pop("author", None),
        **kw,
    }


# ---- history ---------------------------------------------------------------------------


def test_scalar_at_before_between_after() -> None:
    changes = [ch(5, "priority", to_string="Major", from_string="Minor"),
               ch(9, "priority", to_string="Blocker", from_string="Major", hid="2")]  # fmt: skip
    assert scalar_at(changes, "Blocker", day(1), key="to_string") == "Minor"  # value at creation
    assert scalar_at(changes, "Blocker", day(5), key="to_string") == "Major"  # change at s counts
    assert scalar_at(changes, "Blocker", day(20), key="to_string") == "Blocker"
    assert scalar_at([], "Trivial", day(1), key="to_string") == "Trivial"


def test_delta_set_undoes_later_changes_only() -> None:
    changes = [ch(3, "Fix Version", to="10"), ch(6, "Fix Version", frm="10", hid="2"),
               ch(6, "Fix Version", to="11", hid="2")]  # fmt: skip
    assert delta_set_at(changes, ["11"], day(1)) == set()
    assert delta_set_at(changes, ["11"], day(4)) == {"10"}
    assert delta_set_at(changes, ["11"], day(7)) == {"11"}


def test_full_set_labels() -> None:
    changes = [ch(3, "labels", frm="", to="a b"), ch(8, "labels", frm="a b", to="c", hid="2")]
    assert full_set_at(changes, ["c"], day(1)) == set()
    assert full_set_at(changes, ["c"], day(4)) == {"a", "b"}
    assert full_set_at([], ["x", "y"], day(4)) == {"x", "y"}


def test_intervals_delta_and_scalar() -> None:
    fv = [ch(3, "Fix Version", to="10"), ch(6, "Fix Version", frm="10", hid="2")]
    assert intervals(fv, [], D, delta=True) == [("10", day(3), day(6))]
    a = [ch(2, "assignee", frm=None, to="<<|author_key|p1|>>")]
    assert intervals(a, ["<<|author_key|p1|>>"], D, delta=False) == [
        ("<<|author_key|p1|>>", day(2), None)
    ]


def test_person_id() -> None:
    uuid = "34f69aff-7ee8-4eca-9503-2910f40480e8"
    assert person_id(f"<<|author_key|{uuid}|>>") == uuid
    assert person_id("plain") is None and person_id(None) is None


def test_resolution_periods_handle_reopen() -> None:
    changes = [ch(2, "resolution", to="1"), ch(4, "resolution", frm="1", to=None, hid="2"),
               ch(9, "resolution", to="1", hid="3")]  # fmt: skip
    assert resolution_periods(changes, day(9)) == [(day(2), day(4)), (day(9), None)]
    assert resolution_periods([], day(5)) == [(day(5), None)]
    assert resolution_periods([], None) == []


# ---- features ---------------------------------------------------------------------------


def _issue(iid: str, created: float, resolved: float | None = None, **kw) -> dict:
    base = {
        "issue_id": iid,
        "project": "S",
        "created": day(created),
        "resolved": day(resolved) if resolved is not None else None,
        "issue_type": "Bug",
        "priority": "Major",
        "assignee_id": None,
        "reporter_id": "r",
        "creator_id": "c",
        "time_original_estimate_s": None,
        "summary_length": 10,
        "description_length": 0,
        "components": [],
        "labels": [],
        "affects_version_ids": [],
        "fix_version_ids": [],
    }
    return {**base, **kw}


def test_hand_checked_values() -> None:
    p1 = "11111111-1111-4111-8111-111111111111"
    issues = [
        _issue(
            "S:1",
            0,
            fix_version_ids=["10"],
            assignee_id=p1,
            components=["core", "api"],
            priority="Blocker",
        ),  # fmt: skip
        _issue("S:2", 1, resolved=3, fix_version_ids=["10"], assignee_id=p1),
        _issue("S:3", 2, fix_version_ids=["10"]),
        _issue("S:4", 50),  # created after the snapshot
    ]
    changes = [
        ch(4, "priority", from_string="Major", to_string="Blocker"),  # after the snapshot
        ch(4, "Component", to_string="api", hid="2"),
        ch(3, "resolution", to="1", iid="S:2"),
    ]
    comments = [{"issue_id": "S:1", "created": day(1), "author_id": "x"},
                {"issue_id": "S:1", "created": day(30), "author_id": "y"}]  # fmt: skip
    ctx = build_context("S", issues, changes, comments, [])
    f = features_for(ctx, Snapshot("S:1", day(3.5), ("10",)))
    assert f["priority_rank"] == 3.0  # Major at s; Blocker only from day 4
    assert f["n_components"] == 1.0  # "api" added on day 4
    assert f["age_days"] == 3.5 and f["n_comments"] == 1.0
    assert f["release_scope_issues"] == 3.0 and f["release_open_issues"] == 2.0
    assert f["release_resolved_share"] == pytest.approx(1 / 3)
    assert f["project_open_issues"] == 2.0  # S:1, S:3 open; S:2 resolved; S:4 not created
    assert f["assignee_open_issues"] == 1.0  # p1 has S:1 open (S:2 resolved)
    assert f["has_assignee"] == 1.0 and f["is_bug"] == 1.0
    assert f["creator_past_issues"] == 2.0  # S:2, S:3 created before s by "c" (not S:4)
    assert math.isnan(f["project_late_rate_90d"])  # no outcomes known yet


def test_registry_matches_build_output_and_has_20_plus_features() -> None:
    assert len(FEATURE_NAMES) >= 20
    assert len(set(FEATURE_NAMES)) == len(FEATURE_NAMES)
    assert all(f.definition and f.group for f in FEATURES)
    ctx = build_context("JBIDE", [_issue("S:1", 0, fix_version_ids=["10"])], [], [], [])
    lab = {"issue_id": "S:1", "deadline_set_at": day(0), "first_fix_version_ids": ["10"]}
    X = build_features(ctx, snapshots_from_labels([lab]))
    assert list(X.columns) == list(FEATURE_NAMES) and X.index.tolist() == ["S:1"]
    assert X.loc["S:1", "project_JBIDE"] == 1.0 and X.loc["S:1", "project_FLINK"] == 0.0


def test_catalogue_lists_every_registered_feature() -> None:
    from pathlib import Path

    text = (Path(__file__).resolve().parents[2] / "docs" / "feature_catalogue.md").read_text()
    missing = [f.name for f in FEATURES if f"`{f.name}`" not in text]
    assert not missing, f"add to docs/feature_catalogue.md: {missing}"
