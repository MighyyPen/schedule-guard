# Feature catalogue

> **Draft — awaiting group review** (the feature catalogue is owed by Qudus per the meeting brief).
> Prepared for Group 11 (Harrison, Qudus, Marvel, Sayo and Oluwayemi), with drafting assistance from Claude (AI), on 2026-10-22, from `src/schedule_guard/features/registry.py`. The **literature**
> column is left for the group to fill in: no source has been checked yet, and no citation is
> invented here.

**36 features**, all computed at the commitment snapshot (ADR 0005). Every feature
uses only information available at or before `snapshot_time`.
`tests/leakage/test_feature_leakage.py` checks each one by rewriting everything after the
snapshot in simulated projects and requiring an identical value. `tests/leakage/test_harness_detects_leaks.py`
checks that the harness catches deliberately planted leaks.

General rules for every feature:

- **Field values** are rebuilt from `issue_changes` at the snapshot (`features/history.py`); a change at exactly the snapshot counts as known.
- **Resolved or open** status comes from the `resolution` changelog, not the final `resolved` field, because a reopened issue's final date would leak the future.
- **Other issues' outcomes** count only once known: resolved **and** past their deadline, both before the snapshot.
- **Missing values** stay missing (NaN). XGBoost handles them natively; the linear baseline imputes medians and adds missing-value indicators.

## Issue attributes at the snapshot

What the work item is and how it was framed when committed: type, urgency, ownership, size and scope. Rebuilt from the changelog, so later edits are invisible.

| Feature | Definition | Availability at the snapshot | Literature |
|---|---|---|---|
| `is_bug` | Issue type at the snapshot is Bug | Rebuilt from history at the snapshot | *to be added by the group* |
| `is_feature_request` | Type is a feature, improvement, story or similar | Rebuilt from history at the snapshot | *to be added by the group* |
| `is_subtask` | Type is a sub-task or technical task | Rebuilt from history at the snapshot | *to be added by the group* |
| `priority_rank` | Priority on a 1 (trivial/lowest) to 5 (blocker/highest) scale; missing if unknown | Rebuilt from history at the snapshot | *to be added by the group* |
| `has_assignee` | Someone is assigned | Rebuilt from history at the snapshot | *to be added by the group* |
| `assignee_is_reporter` | The assignee is also the reporter | Rebuilt from history at the snapshot | *to be added by the group* |
| `n_components` | Number of components | Rebuilt from history at the snapshot | *to be added by the group* |
| `n_labels` | Number of labels | Rebuilt from history at the snapshot | *to be added by the group* |
| `summary_length` | Summary length in characters | Rebuilt from history at the snapshot | *to be added by the group* |
| `description_length` | Description length in characters | Rebuilt from history at the snapshot | *to be added by the group* |
| `has_original_estimate` | An original time estimate is set | Rebuilt from history at the snapshot | *to be added by the group* |
| `original_estimate_hours` | Original time estimate in hours; missing if none | Rebuilt from history at the snapshot | *to be added by the group* |
| `n_affects_versions` | Number of affected versions | Rebuilt from history at the snapshot | *to be added by the group* |
| `n_links` | Issue links added minus removed so far | Rebuilt from history at the snapshot | *to be added by the group* |
| `n_commitment_versions` | Fix versions in the committed set | Known at commitment (the snapshot) | *to be added by the group* |

## Issue activity up to the snapshot

How much discussion and editing preceded commitment. Often zero, because 38–71% of commitments happen at creation.

| Feature | Definition | Availability at the snapshot | Literature |
|---|---|---|---|
| `age_days` | Days from creation to the snapshot | Rebuilt from history at the snapshot | *to be added by the group* |
| `n_changes` | Changelog items so far | Rebuilt from history at the snapshot | *to be added by the group* |
| `n_comments` | Comments so far | Rebuilt from history at the snapshot | *to be added by the group* |
| `n_status_changes` | Status transitions so far | Rebuilt from history at the snapshot | *to be added by the group* |
| `n_participants` | Distinct people (creator, editors, commenters) so far | Rebuilt from history at the snapshot | *to be added by the group* |

## Committed release at the snapshot

How loaded and how far along the target release was. Release *dates* are deliberately excluded: only their final values exist (ADR 0003).

| Feature | Definition | Availability at the snapshot | Literature |
|---|---|---|---|
| `release_scope_issues` | Issues assigned to the committed release(s) | Rebuilt from history at the snapshot | *to be added by the group* |
| `release_open_issues` | Of those, not resolved at the snapshot | Rebuilt from history at the snapshot | *to be added by the group* |
| `release_resolved_share` | Share of the release's issues already resolved | Rebuilt from history at the snapshot | *to be added by the group* |
| `release_days_active` | Days since the first issue was assigned to the release | Rebuilt from history at the snapshot | *to be added by the group* |

## Project context at the snapshot

Team-wide workload, flow and recent delivery record.

| Feature | Definition | Availability at the snapshot | Literature |
|---|---|---|---|
| `project_open_issues` | Unresolved issues in the project | Rebuilt from history at the snapshot | *to be added by the group* |
| `project_created_30d` | Issues created in the project in the last 30 days | Rebuilt from history at the snapshot | *to be added by the group* |
| `project_resolved_30d` | Resolutions in the project in the last 30 days | Rebuilt from history at the snapshot | *to be added by the group* |
| `project_late_rate_90d` | Late share (0-day) of labelled issues whose outcome became known in the last 90 days; missing if none | Only outcomes known at the snapshot (resolved and deadline passed) | *to be added by the group* |
| `project_labelled_90d` | Number of those labelled issues | Only outcomes known at the snapshot | *to be added by the group* |

## People (anonymised) at the snapshot

The assignee's workload and track record, and the creator's experience. Counts only; ids are dataset UUIDs.

| Feature | Definition | Availability at the snapshot | Literature |
|---|---|---|---|
| `assignee_open_issues` | Unresolved issues assigned to the same person | Rebuilt from history at the snapshot | *to be added by the group* |
| `assignee_past_labelled` | Labelled issues of the same assignee with known outcomes | Only outcomes known at the snapshot | *to be added by the group* |
| `assignee_past_late_rate` | Late share (0-day) of those; missing if none | Only outcomes known at the snapshot | *to be added by the group* |
| `creator_past_issues` | Other issues the same person created before the snapshot | Rebuilt from history at the snapshot | *to be added by the group* |

## Project indicator

Lets the pooled model learn project-level differences.

| Feature | Definition | Availability at the snapshot | Literature |
|---|---|---|---|
| `project_JBIDE` | The issue belongs to JBIDE | Fixed at creation | *to be added by the group* |
| `project_FLINK` | The issue belongs to FLINK | Fixed at creation | *to be added by the group* |
| `project_JRASERVER` | The issue belongs to JRASERVER | Fixed at creation | *to be added by the group* |

## Excluded on purpose

| Candidate | Why excluded |
|---|---|
| Days until the release date | Release dates are final values at crawl and may have moved after the snapshot (ADR 0003). |
| Story points | Almost no story-point history in these projects, so values at the snapshot cannot be rebuilt reliably. |
| Final status, resolution, votes and watchers | Final state at crawl, with no history for votes or watchers. |
| Issue text (keywords, sentiment) | Clean data keeps only text lengths (ADR 0004). |
