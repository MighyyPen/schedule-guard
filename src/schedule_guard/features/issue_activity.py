"""Feature group: activity on the issue between its creation and the snapshot."""

from __future__ import annotations

from datetime import datetime

from schedule_guard.features.context import ProjectContext, Snapshot, count_le


def issue_activity(ctx: ProjectContext, snap: Snapshot, s: datetime) -> dict[str, float]:
    """Age, edits, comments, status changes and participants up to ``s``."""
    iid = snap.issue_id
    i = ctx.issues[iid]
    times = ctx.change_times.get(iid, [])
    comments = [c for c in ctx.comments.get(iid, []) if c[0] <= s]
    people = {a for t, a in ctx.change_authors.get(iid, []) if t <= s and a}
    people |= {a for _, a in comments if a}
    if i.get("creator_id"):
        people.add(i["creator_id"])
    return {
        "age_days": (s - i["created"]).total_seconds() / 86400.0,
        "n_changes": float(count_le(times, s)),
        "n_comments": float(len(comments)),
        "n_status_changes": float(sum(c["at"] <= s for c in ctx.field_changes(iid, "status"))),
        "n_participants": float(len(people)),
    }
