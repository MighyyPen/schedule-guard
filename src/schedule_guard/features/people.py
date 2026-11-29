"""Feature group: the assignee's and creator's workload and track record at the snapshot.

People are anonymised ids; no personal information is used, only counts.
"""

from __future__ import annotations

import math
from datetime import datetime

from schedule_guard.features.context import ProjectContext, Snapshot, assignee_at, count_lt


def people(ctx: ProjectContext, snap: Snapshot, s: datetime) -> dict[str, float]:
    """Assignee workload and past lateness; creator's past issue count (all at ``s``)."""
    iid = snap.issue_id
    a = assignee_at(ctx, iid, s)
    open_assigned = 0.0
    n_past = n_late = 0
    if a is not None:
        member = ctx.assignee_member.get(a)
        if member is not None:
            open_assigned = float(member.at(s) - ctx.assignee_member_resolved[a].at(s))
        known = ctx.outcomes_by_assignee.get(a)
        if known is not None:
            n_past, n_late = known.late_counts(s, exclude=iid)
    creator = ctx.issues[iid].get("creator_id")
    creator_past = 0.0
    if creator:
        # Other issues the same person created before s (this issue itself does not count).
        n = count_lt(ctx.creator_created.get(creator, []), s)
        creator_past = float(n - (ctx.issues[iid]["created"] < s))
    return {
        "assignee_open_issues": open_assigned,
        "assignee_past_labelled": float(n_past),
        "assignee_past_late_rate": n_late / n_past if n_past else math.nan,
        "creator_past_issues": creator_past,
    }
