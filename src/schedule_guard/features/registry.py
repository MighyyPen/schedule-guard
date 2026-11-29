"""The feature registry: every model input, its group, definition and availability rule.

``docs/feature_catalogue.md`` is written from this list, and the leakage tests run once per
entry, so a feature cannot be added without being documented and tested.
"""

from __future__ import annotations

from dataclasses import dataclass

from schedule_guard.config import SELECTED_PROJECTS


@dataclass(frozen=True)
class FeatureSpec:
    """One feature: name, group, plain definition and when its information is available."""

    name: str
    group: str
    definition: str
    available: str = "Rebuilt from history at the snapshot"


_A, _B, _R, _P, _PE, _ID = (
    "issue_attributes", "issue_activity", "release_scope", "project_context", "people",
    "project",
)  # fmt: skip

FEATURES: tuple[FeatureSpec, ...] = (
    FeatureSpec("is_bug", _A, "Issue type at the snapshot is Bug"),
    FeatureSpec("is_feature_request", _A, "Type is a feature, improvement, story or similar"),
    FeatureSpec("is_subtask", _A, "Type is a sub-task or technical task"),
    FeatureSpec(
        "priority_rank",
        _A,
        "Priority on a 1 (trivial/lowest) to 5 (blocker/highest) scale; missing if unknown",
    ),  # fmt: skip
    FeatureSpec("has_assignee", _A, "Someone is assigned"),
    FeatureSpec("assignee_is_reporter", _A, "The assignee is also the reporter"),
    FeatureSpec("n_components", _A, "Number of components"),
    FeatureSpec("n_labels", _A, "Number of labels"),
    FeatureSpec("summary_length", _A, "Summary length in characters"),
    FeatureSpec("description_length", _A, "Description length in characters"),
    FeatureSpec("has_original_estimate", _A, "An original time estimate is set"),
    FeatureSpec("original_estimate_hours", _A, "Original time estimate in hours; missing if none"),
    FeatureSpec("n_affects_versions", _A, "Number of affected versions"),
    FeatureSpec("n_links", _A, "Issue links added minus removed so far"),
    FeatureSpec(
        "n_commitment_versions",
        _A,
        "Fix versions in the committed set",
        "Known at commitment (the snapshot)",
    ),  # fmt: skip
    FeatureSpec("age_days", _B, "Days from creation to the snapshot"),
    FeatureSpec("n_changes", _B, "Changelog items so far"),
    FeatureSpec("n_comments", _B, "Comments so far"),
    FeatureSpec("n_status_changes", _B, "Status transitions so far"),
    FeatureSpec("n_participants", _B, "Distinct people (creator, editors, commenters) so far"),
    FeatureSpec("release_scope_issues", _R, "Issues assigned to the committed release(s)"),
    FeatureSpec("release_open_issues", _R, "Of those, not resolved at the snapshot"),
    FeatureSpec("release_resolved_share", _R, "Share of the release's issues already resolved"),
    FeatureSpec(
        "release_days_active", _R, "Days since the first issue was assigned to the release"
    ),  # fmt: skip
    FeatureSpec("project_open_issues", _P, "Unresolved issues in the project"),
    FeatureSpec("project_created_30d", _P, "Issues created in the project in the last 30 days"),
    FeatureSpec("project_resolved_30d", _P, "Resolutions in the project in the last 30 days"),
    FeatureSpec(
        "project_late_rate_90d",
        _P,
        "Late share (0-day) of labelled issues whose outcome became known in the last 90 days; "
        "missing if none",
        "Only outcomes known at the snapshot (resolved and deadline passed)",
    ),  # fmt: skip
    FeatureSpec(
        "project_labelled_90d",
        _P,
        "Number of those labelled issues",
        "Only outcomes known at the snapshot",
    ),  # fmt: skip
    FeatureSpec("assignee_open_issues", _PE, "Unresolved issues assigned to the same person"),
    FeatureSpec(
        "assignee_past_labelled",
        _PE,
        "Labelled issues of the same assignee with known outcomes",
        "Only outcomes known at the snapshot",
    ),  # fmt: skip
    FeatureSpec(
        "assignee_past_late_rate",
        _PE,
        "Late share (0-day) of those; missing if none",
        "Only outcomes known at the snapshot",
    ),  # fmt: skip
    FeatureSpec(
        "creator_past_issues", _PE, "Other issues the same person created before the snapshot"
    ),
    *(
        FeatureSpec(f"project_{p}", _ID, f"The issue belongs to {p}", "Fixed at creation")
        for _, p in SELECTED_PROJECTS
    ),
)

FEATURE_NAMES: tuple[str, ...] = tuple(f.name for f in FEATURES)
