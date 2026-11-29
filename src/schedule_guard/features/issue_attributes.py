"""Feature group: the issue's own attributes **as they were at the snapshot**.

Every value is rebuilt from the changelog at time ``s``; final-state fields on ``issues`` are
only the starting point that later changes are undone from.
"""

from __future__ import annotations

import math
from datetime import datetime

from schedule_guard.features.context import ProjectContext, Snapshot, assignee_at
from schedule_guard.features.history import delta_set_at, full_set_at, person_id, scalar_at

BUG_TYPES = frozenset({"Bug"})
FEATURE_TYPES = frozenset(
    {
        "New Feature",
        "Improvement",
        "Suggestion",
        "Feature Request",
        "Enhancement",
        "Story",
        "Epic",
        "Wish",
    }  # fmt: skip
)
SUBTASK_TYPES = frozenset({"Sub-task", "Technical task", "Sub-Task"})

#: Ordinal priority: Apache/RedHat names and Atlassian names on one 1–5 scale.
PRIORITY_RANK = {
    "Blocker": 5, "Highest": 5, "Critical": 4, "High": 4, "Major": 3, "Medium": 3,
    "Minor": 2, "Low": 2, "Trivial": 1, "Lowest": 1, "Optional": 1,
}  # fmt: skip


def issue_attributes(ctx: ProjectContext, snap: Snapshot, s: datetime) -> dict[str, float]:
    """Type, priority, people, size and scope of the issue at ``s``."""
    iid = snap.issue_id
    i = ctx.issues[iid]
    ch = lambda f: ctx.field_changes(iid, f)  # noqa: E731

    itype = scalar_at(ch("issuetype"), i.get("issue_type"), s, key="to_string")
    priority = scalar_at(ch("priority"), i.get("priority"), s, key="to_string")
    assignee = assignee_at(ctx, iid, s)
    reporter = (
        person_id(scalar_at(ch("reporter"), None, s)) if ch("reporter") else i.get("reporter_id")
    )
    estimate = scalar_at(ch("timeoriginalestimate"), i.get("time_original_estimate_s"), s)
    estimate_s = float(estimate) if estimate not in (None, "") else math.nan
    summary_len = scalar_at(ch("summary"), i.get("summary_length"), s, key="to_length")
    desc_len = scalar_at(ch("description"), i.get("description_length"), s, key="to_length")
    components = delta_set_at(ch("Component"), i.get("components") or [], s, key="to_string")
    labels = full_set_at(ch("labels"), i.get("labels") or [], s)
    affects = delta_set_at(ch("Version"), i.get("affects_version_ids") or [], s)
    links = sum(1 if c.get("to") else -1 for c in ch("Link") if c["at"] <= s)

    return {
        "is_bug": float(itype in BUG_TYPES),
        "is_feature_request": float(itype in FEATURE_TYPES),
        "is_subtask": float(itype in SUBTASK_TYPES),
        "priority_rank": float(PRIORITY_RANK.get(priority or "", math.nan)),
        "has_assignee": float(assignee is not None),
        "assignee_is_reporter": float(assignee is not None and assignee == reporter),
        "n_components": float(len(components)),
        "n_labels": float(len(labels)),
        "summary_length": float(summary_len or 0),
        "description_length": float(desc_len or 0),
        "has_original_estimate": float(not math.isnan(estimate_s)),
        "original_estimate_hours": estimate_s / 3600.0,
        "n_affects_versions": float(len(affects)),
        "n_links": float(max(links, 0)),
        "n_commitment_versions": float(len(snap.commitment_version_ids)),
    }
