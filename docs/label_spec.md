# Label specification — late (`late-v1`)

**Approved:** the deadline source and projects were approved with
[ADR 0003](decisions/0003-dataset-and-project-selection.md) on 2026-10-22.
**Implemented in:** `src/schedule_guard/labels/late.py` (pure) and
`src/schedule_guard/labels/labeller.py` (stage `label`), stored in the `labels` collection.
**Section 6 (prediction snapshot):** option A approved 2026-10-22 ([ADR 0005](decisions/0005-snapshot-contract-and-model-scope.md)).

## 1. Definition

An issue is **late at tolerance *t*** (t ∈ {0, 1, 7} days, fixed in `config.LATE_TOLERANCE_DAYS`)
if it was **resolved more than *t* days after the end of the release day of the first fix version
it was assigned**.

```latex
\text{days\_late} = \frac{t_{\text{resolved}} - (d_{\text{release}} + 1\,\text{day})}{1\,\text{day}}
\qquad
\text{late}_t = \text{days\_late} > t
```

- **Release day end** is 24:00 UTC on the version's release date. All three Jira servers report
  timestamps in UTC (186,129 of 186,129 `created`/`resolutiondate` values are `+0000`), so this
  equals the end of the day in the server's own timezone.
- **Strict inequality:** an issue resolved exactly at the deadline (or exactly *t* days after) is
  on time at that tolerance.
- **First fix version:** the set of fix versions the issue had when it was first given any (see
  §3). If that set holds several versions, the **earliest-released** one is the deadline: it is
  the first commitment.

In words: *the issue missed the release it was first planned for.* Across the selected projects,
71–85% of late issues were later moved off that first version, against 5–12% of on-time issues
(`reports/stage1_feasibility/fix_version_label_check.csv`).

## 2. Eligibility (exclusion waterfall)

Rules are checked in this order. The first rule that fails is recorded in `exclusions` with
`stage = "label"`.

| # | Reason code | Rule |
|---|---|---|
| 1 | `unresolved` | `resolved` is null at the January 2022 crawl, so the outcome is unknown. |
| 2 | `not_completed` | The resolution means the work was not done (Duplicate, Won't Fix, Cannot Reproduce, Incomplete, …). The list is `NON_COMPLETION_RESOLUTIONS` in `ingest/feasibility.py`. |
| 3 | `no_fix_version` | The issue never had a fix version. |
| 4 | `fix_version_set_at_or_after_resolution` | The first fix version was assigned at or after resolution: bookkeeping, not a plan. |
| 5 | `fix_version_without_release_date` | No version in the first set has a release date. |
| 6 | `fix_version_set_after_release` | The first assignment happened after that version's release day ended (retrospective). |

Rules 4 and 6 are the **no-hindsight guarantee**: every labelled issue had its deadline known
strictly before it was resolved and strictly before the deadline passed (tested in
`tests/leakage/test_label_deadline_before_resolution.py`).

## 3. Reconstructing the first fix-version set

Jira's changelog records each Fix Version change as one item that either **adds** a version
(`to` = version id) or **removes** one (`from` = version id). Starting from the issue's final
fix versions and undoing every change from newest to oldest gives the set at creation:

- If that set is non-empty, it was assigned **at creation** (`deadline_set_at = created`).
- Otherwise the first change that adds a version is the first assignment
  (`deadline_set_at` = that change's time, set = that one version).

Changes are ordered by time, then numeric history id, then item position. Every stored changelog
is complete (`issues.changelog_complete` is true for all 100,010 issues), so nothing is missing
from the reconstruction.

## 4. Results (`reports/stage3_labels/`)

| Project | Clean issues | Labelled | Late 0 d | Late 1 d | Late 7 d |
|---|---:|---:|---:|---:|---:|
| JBIDE | 27,295 | 15,946 (58.4%) | 3,045 (19.1%) | 2,901 (18.2%) | 2,590 (16.2%) |
| FLINK | 25,492 | 8,115 (31.8%) | 987 (12.2%) | 954 (11.8%) | 887 (10.9%) |
| JRASERVER | 47,223 | 5,765 (12.2%) | 1,033 (17.9%) | 942 (16.3%) | 804 (13.9%) |
| **All** | **100,010** | **29,826 (29.8%)** | **5,065 (17.0%)** | **4,797 (16.1%)** | **4,281 (14.4%)** |

Exclusions by reason (share of clean issues):

| Reason | JBIDE | FLINK | JRASERVER |
|---|---:|---:|---:|
| `unresolved` | 1,250 (4.6%) | 4,094 (16.1%) | 8,547 (18.1%) |
| `not_completed` | 5,974 (21.9%) | 5,046 (19.8%) | 24,920 (52.8%) |
| `no_fix_version` | 249 (0.9%) | 1,615 (6.3%) | 2,953 (6.3%) |
| `fix_version_set_at_or_after_resolution` | 1,285 (4.7%) | 4,981 (19.5%) | 2,079 (4.4%) |
| `fix_version_without_release_date` | 2,092 (7.7%) | 1,531 (6.0%) | 2,480 (5.3%) |
| `fix_version_set_after_release` | 499 (1.8%) | 110 (0.4%) | 479 (1.0%) |

JRASERVER is Atlassian's public tracker for Jira Server. Over half its issues close without the
work being done. Of those 24,920 issues, 56.8% are Suggestions. Across all of them, the
resolutions are Won't Fix or Won't Do (46.2%), Duplicate (18.6%) and Timed out (14.2%). That
explains its low labelled share.

## 5. Verification

- **Unit tests:** `tests/unit/test_labels.py` (25) covers each exclusion rule, reconstruction of
  the first set (moves, removals, same-second ordering), strict tolerance boundaries at 0, 1 and
  7 days, the earliest-released version winning, and undated versions being ignored.
- **Leakage tests:** `tests/leakage/test_label_deadline_before_resolution.py` checks 2,000
  random issues (seed 42): every label has `created ≤ deadline_set_at < resolved` and
  `deadline_set_at < deadline`.
- **Integration test:** `tests/integration/test_labeller.py` checks that stored labels and
  exclusions reconcile with clean issues and that a re-run does not duplicate them.
- **Independent cross-check:** stage 1's separate implementation, re-run on the stored raw
  documents, labels the same 29,826 issues with identical `days_late` and 0 flag disagreements
  (`reports/stage3_labels/cross_check_stage1.py` → `cross_check_stage1.txt`).

## 6. Prediction snapshot — option A approved (ADR 0005)

The label is per issue. A model still needs a **snapshot time**: the moment a prediction is made.
Every feature may only use information available at that moment (CLAUDE.md §5.1). Timing in the
labelled data:

| Project | Deadline set at creation | Median days, commitment → deadline | Median days, commitment → resolution | Resolved < 1 day after commitment |
|---|---:|---:|---:|---:|
| FLINK | 70.5% | 67.6 | 6.9 | 20.3% |
| JBIDE | 61.0% | 33.6 | 5.2 | 32.5% |
| JRASERVER | 37.9% | 28.0 | 12.0 | 21.3% |

| Option | Snapshot | Rows | For | Against |
|---|---|---|---|---|
| **A (recommended)** | Once per issue, at `deadline_set_at` (commitment) | 29,826 | Every labelled issue is used exactly once. It is the earliest point where "will it make its release?" can be asked. Splits are simple and nothing is double-counted. | Little history about the issue itself (often just created), so the signal relies on issue attributes and project context (workload, version, team, recent lateness). |
| B | Once per issue, 24 h after commitment, if still open and before the deadline | ~22,000 | Some early activity is visible. | Drops the 20–33% quick fixes, so it predicts only for slower issues. |
| C | Weekly while open and before the deadline | several per slow issue (not yet measured) | Matches a live risk list; activity-based features become meaningful. | Rows from the same issue are correlated, so splits must keep each issue on one side and evaluation must weight issues. More data and complexity. |

**Decision (ADR 0005):** option A for the main study. C remains an optional stage 8
sensitivity analysis. Under A, a prediction is identified by `issue_id`, `model_version` and
`tolerance_days`, and `snapshot_time = deadline_set_at`.

Maintained by Group 11
