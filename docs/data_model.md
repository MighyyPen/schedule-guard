# Data model

MongoDB database `schedule_guard` on the project-only instance (`127.0.0.1:27018`, auth
required; `make db-start`). Every collection has a `$jsonSchema` validator (strict, error on
violation) defined in `src/schedule_guard/db/schemas.py`; **this page and that file must change
together**. Integration tests (`tests/integration/test_schemas.py`) check that the validators
accept normalised records and reject malformed ones.

Conventions:

- **Times are UTC**, stored as BSON dates (PyMongo returns naive `datetime` objects in UTC).
  Jira's own offsets are converted on import.
- **People are anonymised ids:** the dataset's UUID4 masks (`*_id` fields). No names, emails or
  free text are stored outside `raw_issues`.
- **`issue_id` = `<repo>:<jira numeric id>`** (e.g. `RedHat:14378072`). Jira keys can change when
  an issue moves between projects, so keys are attributes, not identifiers.
- **Final state vs history:** fields on `issues` are the state at the January 2022 crawl. An
  issue's state at an earlier time comes **only** from `issue_changes`. Feature builders must
  never read final-state fields as if they were known at a snapshot (CLAUDE.md §5.1).

The prediction/explanation field contract (CLAUDE.md §13) is at the end of this page,
**approved 2026-10-22** (ADR 0005).

## Collections

| Collection | One document per | Written by | Purpose |
|---|---|---|---|
| `raw_issues` | issue | import | The raw Jira API document, kept for re-cleaning (zstd-compressed). |
| `issues` | issue | clean | Typed identity, type, timestamps, people and final state. |
| `issue_changes` | changelog item | clean | Timestamped field changes: the history every snapshot feature uses. |
| `comments` | comment | clean | Comment timestamps, author id and body length (no text). |
| `versions` | fix/affects version | clean | Version names and **final** release dates (label only, never features: ADR 0003). |
| `labels` | labelled issue | label | The late label at 0/1/7 days and the deadline it was measured against (`docs/label_spec.md`). |
| `exclusions` | dropped record | import, clean, label | The issue id, stage and reason code for every record a step drops. |
| `pipeline_runs` | stage run | pipeline | Run id, stage, start/finish time and a summary of counts. |

### `raw_issues`

| Field | Type | Notes |
|---|---|---|
| `_id`, `issue_id` | string | `<repo>:<jira id>` |
| `repo` | string | Dataset collection, e.g. `RedHat` |
| `project` | string | Project key at crawl, e.g. `JBIDE` |
| `doc` | object | The unmodified Jira issue document (fields + changelog) |

Indexes: `project`.

### `issues`

| Field | Type | Notes |
|---|---|---|
| `_id`, `issue_id` | string | `<repo>:<jira id>` |
| `repo`, `project`, `key`, `jira_id` | string | |
| `issue_type` | string \| null | e.g. Bug, Feature Request, Sub-task |
| `is_subtask` | bool | |
| `parent_jira_id` | string \| null | Parent's Jira id for sub-tasks |
| `priority`, `status`, `status_category`, `resolution` | string \| null | Final values |
| `created` | date | |
| `updated`, `resolved` | date \| null | `resolved` null = unresolved at crawl |
| `reporter_id`, `creator_id`, `assignee_id` | string \| null | Anonymised UUIDs |
| `components`, `labels` | string[] | Final values, sorted |
| `fix_version_ids`, `affects_version_ids` | string[] | Final values; join `versions.version_id` |
| `sprint_ids` | string[] | Final values |
| `story_points` | double \| null | Final value |
| `time_original_estimate_s` | int \| null | Final value, seconds |
| `summary_length`, `description_length` | int | Characters (text itself not stored) |
| `n_changes`, `n_comments` | int | Over the whole lifetime: **not** snapshot features |
| `changelog_total` | int | Histories the Jira API reported |
| `changelog_complete` | bool | False if the stored changelog is shorter than `changelog_total` |
| `n_histories_before_created` | int | Changelog entries dated before `created` (e.g. imported issues) |

Indexes: `(project, created)`; `key` unique.

### `issue_changes`

| Field | Type | Notes |
|---|---|---|
| `issue_id`, `project` | string | |
| `at` | date | When the change happened |
| `history_id` | string | Jira changelog history id; one history can hold several items |
| `seq` | int | Item position within the history |
| `author_id` | string \| null | Anonymised UUID |
| `field`, `field_type` | string | e.g. `status`/`jira`, `Fix Version`/`jira`, `Sprint`/`custom` |
| `from`, `to` | string \| null | Raw ids or values |
| `from_string`, `to_string` | string \| null | Display values; **null for text fields** |
| `from_length`, `to_length` | int \| null | Lengths, set only for text fields (description, summary, …) |

Indexes: `(issue_id, history_id, seq)` unique; `(issue_id, at)`; `(project, field, at)`.

### `comments`

| Field | Type | Notes |
|---|---|---|
| `issue_id`, `project`, `comment_id` | string | |
| `created` | date | |
| `updated` | date \| null | |
| `author_id` | string \| null | Anonymised UUID |
| `body_length` | int | Characters (text not stored) |

Indexes: `(issue_id, comment_id)` unique; `(project, created)`.

### `versions`

| Field | Type | Notes |
|---|---|---|
| `_id` | string | `<repo>:<version id>` |
| `repo`, `project`, `version_id`, `name` | string | |
| `release_date` | date \| null | **Final** release date at crawl; may have moved after any snapshot |
| `released`, `archived` | bool | Final flags |

Indexes: `(project, version_id)` unique.

### `labels`

Only eligible issues (`docs/label_spec.md` §2). Labels may use the outcome; **no field here may be
used as a feature** except `deadline_set_at` as the snapshot time.

| Field | Type | Notes |
|---|---|---|
| `_id`, `issue_id` | string | `<repo>:<jira id>` |
| `project` | string | |
| `label_version` | string | `late-v1` |
| `first_fix_version_ids` | string[] | The first set of fix versions assigned |
| `deadline_version_id` | string | Earliest-released version in that set |
| `release_date` | date | Midnight UTC of its release day (final value at crawl) |
| `deadline` | date | `release_date` + 1 day |
| `deadline_set_at` | date | When the first set was assigned (`created` if at creation) |
| `created`, `resolved` | date | Copied from `issues` |
| `days_late` | double | `(resolved − deadline)` in days; negative = early |
| `late_0d`, `late_1d`, `late_7d` | bool | `days_late > t` |

Indexes: `(project, deadline_set_at)`.

### `exclusions`

| Field | Type | Notes |
|---|---|---|
| `issue_id` | string | |
| `project` | string \| null | |
| `stage` | string | `import`, `clean` or `label` |
| `reason` | string | A code from `schedule_guard.clean.exclusions.REASONS` |
| `run_id` | string | The pipeline run that recorded it |

Indexes: `(run_id, stage, reason)`; `issue_id`.

### `pipeline_runs`

| Field | Type | Notes |
|---|---|---|
| `_id` | string | `<run id>:<stage>` |
| `stage` | string | |
| `started` | date | |
| `finished` | date \| null | |
| `summary` | object | Counts for the run (extra fields allowed) |

## Access

| User | Database | Roles | Used by |
|---|---|---|---|
| `sg_admin` | `admin` | `root` | Administration only (`MONGO_ADMIN_URI`) |
| `sg_pipeline` | `schedule_guard` | `readWrite`, `dbAdmin` | The pipeline (`MONGO_URI`) |
| `sg_test` | `schedule_guard_test` | `readWrite`, `dbAdmin` | Integration tests (`MONGO_TEST_URI`) |

A read-only user for the Streamlit app is added in stage 7 (the app must not write).

## Prediction and explanation contract — approved (ADR 0005)

The pipeline writes these collections and the Streamlit app only reads them. Mock data used
before the final model exists must match them exactly (CLAUDE.md §7). After approval they change
only by ADR. Snapshot option A (`docs/label_spec.md` §6): one prediction per issue, model
version and tolerance.

**Key:** `issue_id` + `model_version` + `tolerance_days`. `_id` is
`"<issue_id>|<model_version>|<tolerance_days>"`. One trained model per tolerance.

### `predictions`

| Field | Type | Notes |
|---|---|---|
| `_id` | string | See key above |
| `issue_id` | string | Joins `issues` / `labels` |
| `display_id` | string | Anonymised id shown in the app: `<project>-<10 hex>` from a salted hash of `issue_id` (salt fixed in code, so stable); unique per model version, enforced at store time (ADR 0007) |
| `project` | string | |
| `model_version` | string | e.g. `xgb-late-v1-2026-11-01-<git sha7>` |
| `model_type` | string | `xgboost`, `logistic_regression`, `random_forest` or `prevalence` |
| `tolerance_days` | int | 0, 1 or 7 |
| `snapshot_time` | date | `labels.deadline_set_at` |
| `split` | string | `train`, `validation` or `test` (time-ordered; set by the evaluation protocol) |
| `probability_late` | double | **Calibrated** probability, 0–1 |
| `threshold` | double | Decision threshold chosen on validation folds, never on test |
| `predicted_late` | bool | `probability_late >= threshold` |
| `actual_late` | bool | From `labels`; shown only for evaluation, never used to predict |
| `created_at` | date | When the record was written |

Indexes: `(model_version, tolerance_days, split, probability_late)` for the risk list;
`issue_id`.

### `models` (stage 5; supports the contract, not part of it)

One document per trained model version. The app uses `current = true` to choose which version
to show for each model type and tolerance. Older versions stay stored.

| Field | Type | Notes |
|---|---|---|
| `_id`, `model_version` | string | e.g. `xgb-late-v1-0d-1a2b3c4d`: a hash of type, tolerance, parameters, features, label version, seed and training rows, so a re-run gives the same id |
| `model_type` | string | |
| `tolerance_days` | int | |
| `current` | bool | The version produced by the latest run |
| `params` | object \| null | Selected configuration (null for prevalence) |
| `config_index` | int | Its position in the pre-committed search (`models/search.py`) |
| `cv_auc_pr`, `cv_auc_pr_mean` | double[], double | Validation AUC-PR per fold, and their mean |
| `platt_a`, `platt_b` | double | Calibration: `p = sigmoid(a · raw_score + b)` |
| `threshold`, `oof_f1` | double | F1-maximising threshold on validation, and that F1 |
| `n_train_final` | int | Development rows with known outcomes used for the final fit |
| `features`, `label_version`, `test_cutoff` | string[], string, date | |
| `artifact_path` | string | Model file under `data/models/` (gitignored) |
| `git_commit`, `created_at` | string, date | |

Indexes: `(model_type, tolerance_days, current)`.

**Stored predictions:** validation rows get their out-of-fold score from model selection; test
rows get the final model's score. Rows used only for training get none, because in-sample
scores would be misleading.

### `explanations`

One per **test-period** prediction of each current XGBoost model (same `_id` as the
prediction; implemented in stage 6).

| Field | Type | Notes |
|---|---|---|
| `_id`, `issue_id`, `display_id`, `model_version`, `tolerance_days`, `snapshot_time` | as above | |
| `base_value` | double | TreeSHAP expected value, in **log-odds** (the model's raw margin) |
| `model_output` | double | The model's raw margin for this issue, in log-odds |
| `additivity_error` | double | `abs(base_value + Σ shap − model_output)`; must be ≤ 1e-5 (ADR 0006; tested) |
| `contributions` | array | One object per feature: `feature` (string), `value` (double \| null, the feature's value at the snapshot), `shap` (double, log-odds), `rank` (int, 1 = largest \|shap\|) |
| `statements` | array | Text shown to users: `text` (string), `feature` (string), `shap` (double). Each comes from one `contributions` entry via the fixed template; no free text |
| `template_version` | string | Version of the text template |
| `created_at` | date | |

### `feature_importance`

| Field | Type | Notes |
|---|---|---|
| `_id` | string | `"<model_version>|<tolerance_days>|<feature>"` |
| `model_version`, `tolerance_days`, `feature` | string, int, string | |
| `mean_abs_shap` | double | Mean \|SHAP\| over test-period predictions, log-odds |
| `rank` | int | 1 = most important |
| `n_predictions` | int | Predictions averaged over |

### Decisions made with the contract (ADR 0005)

1. **Calibration vs additivity:** SHAP values add up to the model's **raw log-odds**, not the
   calibrated probability. The app would show the calibrated probability as the risk. It would
   explain the raw score, stating that contributions are on the model's internal scale and that
   higher means more likely late. Calibration is monotonic, so the risk ranking is unchanged.
   *Approved.*
2. **Models per tolerance:** one model per tolerance, three per model type. *Approved.*
3. **Explanations for baselines:** XGBoost only (TreeSHAP); baselines get predictions but no
   explanations. *Approved with the contract.*

   Maintained by Group 11
