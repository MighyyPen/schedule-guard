"""Feature group: the project's workload and recent delivery record at the snapshot."""

from __future__ import annotations

import math
from datetime import datetime, timedelta

from schedule_guard.features.context import ProjectContext, Snapshot, count_le

WINDOW_DAYS = 30
LATE_WINDOW_DAYS = 90


def project_context(ctx: ProjectContext, snap: Snapshot, s: datetime) -> dict[str, float]:
    """Open issues, inflow and outflow, and recent late rate in the project at ``s``."""
    w = s - timedelta(days=WINDOW_DAYS)
    lw = s - timedelta(days=LATE_WINDOW_DAYS)
    created = count_le(ctx.created_sorted, s)
    assert ctx.outcomes is not None
    n_recent, n_late = ctx.outcomes.late_counts(s, exclude=snap.issue_id, known_after=lw)
    return {
        "project_open_issues": float(created - ctx.resolved_counter.at(s)),
        "project_created_30d": float(created - count_le(ctx.created_sorted, w)),
        "project_resolved_30d": float(ctx.resolved_counter.started_in(w, s)),
        "project_late_rate_90d": n_late / n_recent if n_recent else math.nan,
        "project_labelled_90d": float(n_recent),
    }
