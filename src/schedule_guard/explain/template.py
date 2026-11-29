"""The fixed, rule-based explanation template (CLAUDE.md §5.6–§5.7).

Every statement is produced by :func:`statement` from exactly one ``(feature, value, shap)``
triple, so each sentence traces to one stored SHAP value. No free text and no language model.
The wording says a feature *contributed to* the prediction, never that it caused a delay.
SHAP values are on the model's log-odds scale (ADR 0005), and the sentence says so.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence

from schedule_guard.features.registry import FEATURE_NAMES

TEMPLATE_VERSION = "tmpl-v1"

#: Statements shown per explanation: the largest |SHAP| first, at most this many.
MAX_STATEMENTS = 5
#: Contributions smaller than this (log-odds) are too small to state.
MIN_ABS_SHAP = 0.01

_PRIORITY = {
    1: "trivial/lowest",
    2: "minor/low",
    3: "major/medium",
    4: "critical/high",
    5: "blocker/highest",
}

#: feature -> (label shown to users, value kind). Every registered feature must be here.
FEATURE_TEXT: dict[str, tuple[str, str]] = {
    "is_bug": ("Issue is a bug", "bool"),
    "is_feature_request": ("Issue is a feature or improvement", "bool"),
    "is_subtask": ("Issue is a sub-task", "bool"),
    "priority_rank": ("Priority", "priority"),
    "has_assignee": ("Someone is assigned", "bool"),
    "assignee_is_reporter": ("Assignee is also the reporter", "bool"),
    "n_components": ("Components", "count"),
    "n_labels": ("Labels", "count"),
    "summary_length": ("Summary length", "chars"),
    "description_length": ("Description length", "chars"),
    "has_original_estimate": ("Has a time estimate", "bool"),
    "original_estimate_hours": ("Original time estimate", "hours"),
    "n_affects_versions": ("Affected versions", "count"),
    "n_links": ("Linked issues", "count"),
    "n_commitment_versions": ("Releases committed to", "count"),
    "age_days": ("Issue age at commitment", "days"),
    "n_changes": ("Edits before commitment", "count"),
    "n_comments": ("Comments before commitment", "count"),
    "n_status_changes": ("Status changes before commitment", "count"),
    "n_participants": ("People involved so far", "count"),
    "release_scope_issues": ("Issues in the committed release", "count"),
    "release_open_issues": ("Open issues in the committed release", "count"),
    "release_resolved_share": ("Share of the release already resolved", "rate"),
    "release_days_active": ("Days the release has been collecting issues", "days"),
    "project_open_issues": ("Open issues in the project", "count"),
    "project_created_30d": ("Issues created in the project (last 30 days)", "count"),
    "project_resolved_30d": ("Issues resolved in the project (last 30 days)", "count"),
    "project_late_rate_90d": ("Recent late share in the project (90 days)", "rate"),
    "project_labelled_90d": ("Recently settled issues in the project (90 days)", "count"),
    "assignee_open_issues": ("Assignee's open issues", "count"),
    "assignee_past_labelled": ("Assignee's past issues with known outcome", "count"),
    "assignee_past_late_rate": ("Assignee's past late share", "rate"),
    "creator_past_issues": ("Creator's earlier issues", "count"),
    "project_JBIDE": ("Project is JBIDE", "bool"),
    "project_FLINK": ("Project is FLINK", "bool"),
    "project_JRASERVER": ("Project is JRASERVER", "bool"),
}


def value_text(feature: str, value: float | None) -> str:
    """The feature's value as shown to users."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "unknown"
    kind = FEATURE_TEXT[feature][1]
    if kind == "bool":
        return "yes" if value >= 0.5 else "no"
    if kind == "priority":
        return _PRIORITY.get(int(round(value)), "unknown")
    if kind == "rate":
        return f"{value:.0%}"
    if kind == "days":
        return f"{value:.0f} day" + ("" if round(value) == 1 else "s")
    if kind == "hours":
        return f"{value:.0f} hour" + ("" if round(value) == 1 else "s")
    if kind == "chars":
        return f"{value:.0f} characters"
    return f"{value:.0f}"


def statement(feature: str, value: float | None, shap: float) -> str:
    """One sentence for one contribution. Deterministic: same inputs, same text."""
    label = FEATURE_TEXT[feature][0]
    direction = "higher" if shap > 0 else "lower"
    return (
        f"{label}: {value_text(feature, value)}. This contributed to a {direction} "
        f"predicted risk of being late ({shap:+.2f} on the model's log-odds scale)."
    )


def statements(contributions: Sequence[Mapping]) -> list[dict]:
    """Statements for the largest contributions (``contributions`` sorted by rank)."""
    out = []
    for c in contributions:
        if len(out) >= MAX_STATEMENTS:
            break
        if abs(c["shap"]) < MIN_ABS_SHAP:
            continue
        out.append(
            {
                "text": statement(c["feature"], c["value"], c["shap"]),
                "feature": c["feature"],
                "shap": c["shap"],
            }
        )
    return out


def missing_templates() -> list[str]:
    """Registered features with no template entry (must be empty)."""
    return [f for f in FEATURE_NAMES if f not in FEATURE_TEXT]
