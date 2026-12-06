# Stage 6 — Explanations

**Result:** 17,922 TreeSHAP explanations are stored, one for every test-period prediction of the
three current XGBoost models (5,974 each). Each explanation holds 36 ranked contributions and 5
template statements. Every one passes additivity at 1e-5 (ADR 0006), 145 (0.8%) exceed the
original 1e-6 through 32-bit rounding, and all 89,610 statements trace exactly to a stored SHAP
value. `make reproduce` now runs import → clean → label → features → train → explain.

## Global importance (mean |SHAP|, test period; `reports/stage6_explanations/feature_importance.csv`)

The top three are identical at every tolerance:

1. `project_open_issues` (0.181 at 0 days): project workload at commitment;
2. `assignee_past_late_rate` (0.172): the assignee's late share on issues with known outcomes;
3. `release_resolved_share` (0.111): how far the committed release had progressed.

Then: `assignee_is_reporter`, `priority_rank`, `age_days`, `creator_past_issues`. These are
model contributions, not causes, and they are interpreted in stage 8 (RQ2).

## What was built

| Component | Purpose |
|---|---|
| `explain/shap_values.py` | Exact TreeSHAP on the raw log-odds score (the margin), with additivity errors; tolerance 1e-5, original 1e-6 kept for reporting. |
| `explain/template.py` | Fixed rule-based sentences, one per (feature, value, SHAP): label, value in plain units, "contributed to a higher/lower predicted risk", and the SHAP value on the log-odds scale. Top 5 contributions with \|SHAP\| ≥ 0.01. Version `tmpl-v1`. |
| `explain/explanations.py` | Contract documents sharing their prediction's `_id`; mean-\|SHAP\| `feature_importance`; `recompute(issue_id, model_version)`. |
| `db/schemas.py` | Strict validators for `explanations` (nested contributions and statements) and `feature_importance`. |

Run time: 6 seconds for all three models.

## How it was tested

- **Agreement:** `shap` equals XGBoost's own built-in TreeSHAP exactly, and the margin equals
  the model's probability on the log-odds scale.
- **Template:** every registered feature has an entry. For every feature, in both directions,
  the sentence says "contributed to", never contains "caus…", and states a direction that
  matches the SHAP sign. Values are formatted per kind (yes/no, %, days, priority names,
  "unknown").
- **Traceability and completeness:** each statement regenerates exactly from one contribution.
  Contributions cover all 36 features, ranked by |SHAP|, and add up to the stored output.
- **Recompute (integration):** freshly recomputed explanations equal the stored documents, and
  a re-run replaces rather than duplicates.
- **Real data (`reports/stage6_explanations/verify_explanations.py`):** checks every stored
  explanation. Found 0 missing, 0 above 1e-5, 0 untraceable statements, 0 causal wording and
  0 id mismatches, and 90 of 90 recomputations equal.
- **Totals:** `make test`: 274 passed.

## Decisions, issues and limitations

- **Additivity tolerance (ADR 0006, approved):** XGBoost's 32-bit arithmetic exceeds the
  original 1e-6, so the tolerance was changed to 1e-5 before any explanation was stored. Counts
  at both are reported.
- **Pre-measurement corrected:** the first estimate summed SHAP values in 32-bit and reported
  159 gaps above 1e-6. The stored explanations (64-bit sums) give 145. The ADR records the
  correction.
- **Scale limit:** gaps grow with the raw output. An extreme test model (outputs ±11) reached
  1.2e-5, so the tolerance holds for these models but not for any model.
- **Raw scale:** explanations are on the raw log-odds scale. The app shows calibrated risk and
  states that contributions use the model's internal scale (ADR 0005).
- **Missing values:** a missing value (e.g. no past assignee outcomes) is a value the model
  uses. It appears in sentences as "unknown" and can contribute either way.
- **Modest scores:** the highest calibrated risk in the test period is 0.48, which fits the
  modest predictive signal. Stage 8 reports the test-period performance.

Maintained by Group 11
