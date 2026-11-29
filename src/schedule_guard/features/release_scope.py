"""Feature group: the release the issue was committed to, as it stood at the snapshot.

Counts issue-to-version assignments in the committed version(s) at ``s``. Release *dates* are
never used: the dataset only has their final values (ADR 0003).
"""

from __future__ import annotations

import math
from datetime import datetime

from schedule_guard.features.context import ProjectContext, Snapshot, count_le


def release_scope(ctx: ProjectContext, snap: Snapshot, s: datetime) -> dict[str, float]:
    """Size, open work and age of the committed release at ``s``."""
    scope = open_ = 0
    first: datetime | None = None
    for v in snap.commitment_version_ids:
        member = ctx.version_member.get(v)
        if member is None:
            continue
        n = member.at(s)
        scope += n
        open_ += n - ctx.version_member_resolved[v].at(s)
        starts = ctx.version_first_start[v]
        if count_le(starts, s) and (first is None or starts[0] < first):
            first = starts[0]
    return {
        "release_scope_issues": float(scope),
        "release_open_issues": float(open_),
        "release_resolved_share": (scope - open_) / scope if scope else math.nan,
        "release_days_active": (s - first).total_seconds() / 86400.0 if first else 0.0,
    }
