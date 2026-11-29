"""Exclusion reasons: every record a pipeline step drops is recorded with one of these codes.

The exclusion report (``reports/stage2_clean/``) counts them per project; the exclusion rate is
a reported result (CLAUDE.md §7). Stage 3 adds label-eligibility reasons with ``stage="label"``.
"""

from __future__ import annotations

from dataclasses import dataclass

from schedule_guard.labels.late import LABEL_EXCLUSIONS


@dataclass(frozen=True)
class Reason:
    """An exclusion reason: code, the pipeline stage that applies it, and a plain description."""

    code: str
    stage: str
    description: str


REASONS: dict[str, Reason] = {
    r.code: r
    for r in (
        Reason(
            "duplicate_issue",
            "import",
            "The same issue (repository + Jira id) appeared more than once in the archive; the "
            "copy with the latest `updated` time is kept.",
        ),
        Reason("missing_id", "clean", "The issue has no Jira id, so it cannot be identified."),
        Reason(
            "missing_created",
            "clean",
            "The issue's creation time is missing or unparseable, so no snapshot can be placed.",
        ),
        Reason(
            "resolved_before_created",
            "clean",
            "The resolution time is earlier than the creation time (inconsistent record).",
        ),
        *(Reason(code, "label", text) for code, text in LABEL_EXCLUSIONS),
    )
}

#: Stage order for the exclusion waterfall.
STAGE_ORDER: tuple[str, ...] = ("import", "clean", "label")


def exclusion_record(issue_id: str, project: str | None, code: str, run_id: str) -> dict:
    """An ``exclusions`` document for one dropped record (validated against ``REASONS``)."""
    reason = REASONS[code]
    return {
        "issue_id": issue_id,
        "project": project,
        "stage": reason.stage,
        "reason": code,
        "run_id": run_id,
    }
