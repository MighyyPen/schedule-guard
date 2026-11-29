"""Shared helpers for the stage 9 scripts: the supplementary access log (protocol §10)."""

from __future__ import annotations

import csv
from datetime import UTC, datetime
from pathlib import Path

from schedule_guard.models.store import git_commit

OUT = Path(__file__).resolve().parent


def log_access(script: str, reads: str, purpose: str) -> None:
    """Append one row to ``supplementary_access_log.csv`` (what was read, by which script)."""
    path = OUT / "supplementary_access_log.csv"
    new = not path.exists()
    with path.open("a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["utc_time", "git_commit", "script", "reads", "purpose"])
        w.writerow(
            [datetime.now(UTC).isoformat(timespec="seconds"), git_commit(), script, reads, purpose]
        )
