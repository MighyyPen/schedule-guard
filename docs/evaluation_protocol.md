# Evaluation protocol

> **Draft — awaiting group review** (owed by Oluwayemi per the meeting brief). Drafted by Claude
> on 2026-10-22 so modelling can proceed, as CLAUDE.md §13 instructs. It is committed **before any
> model has been trained** (CLAUDE.md §5.4). From this commit on, any change to splits, metrics,
> decision rules or comparisons is recorded as an ADR with its reason. A change is never made
> because of results.

## 1. Data and unit of analysis

- **Rows:** one row per labelled issue (29,826): label `late-v1` (`docs/label_spec.md`) at the
  commitment snapshot (ADR 0005), with the 36 features in `docs/feature_catalogue.md`.
- **Targets:** `late_0d`, `late_1d` and `late_7d`. Each tolerance gets its own model per model
  type (ADR 0005).
- **Pooling:** one pooled model across JBIDE, FLINK and JRASERVER, with project indicator
  features. Results are reported pooled and per project.

## 2. Time-ordered splits (no shuffling, ever)

All rows are ordered by `snapshot_time`.

| Split | Rule | Size |
|---|---|---|
| **Test** | `snapshot_time ≥ 2019-07-12 00:00 UTC` (about the 80th percentile of snapshot times, fixed here) | 5,974 (FLINK 4,753; JBIDE 925; JRASERVER 296) |
| **Development** | `snapshot_time < 2019-07-12 00:00 UTC` | 23,852 |

**Embargo (no label leakage across a boundary):** a training row is used for an evaluation block
starting at time *b* only if its outcome was known before *b*. That means `resolved < b` and
`deadline < b`, matching the feature rule in `features/context.py`. For the final model,
*b* = 2019-07-12. This drops from final training the 504 development issues that were still
unresolved, or whose deadline had not yet passed, at the cutoff.

**Validation folds (for tuning, selection, calibration and thresholds):** expanding window over
development data. The block boundaries are the 60th, 70th, 80th and 90th percentiles of
development snapshot times, giving 4 folds. Fold *k* trains on rows before boundary *k* (with
the embargo) and validates on rows from boundary *k* up to boundary *k+1* (or the cutoff).

**The test period is untouched** until the single final evaluation (§6). No tuning, feature
selection, threshold choice, calibration fitting or early stopping looks at test rows.

## 3. Models

| Model | Library | Purpose |
|---|---|---|
| XGBoost | `xgboost` | Main model; explained with TreeSHAP |
| Logistic regression | `scikit-learn` | Linear baseline (median imputation + missing indicators, standardised) |
| Random forest | `scikit-learn` | Non-linear baseline |
| Prevalence | — | Constant score = training late rate. AUC-PR equals prevalence; at any threshold it predicts all-late or all-on-time |

- **Class imbalance:** handled by class weights (`scale_pos_weight` / `class_weight="balanced"`),
  never by resampling the validation or test data.
- **Seeds:** all seeds come from `config.RANDOM_SEED` (42).
- **Interim model (stage 4):** default parameters, evaluated on validation folds only.
- **Tuning (stage 5):** random search, 50 configurations per model type and tolerance, scored by
  mean validation AUC-PR across the 4 folds. Search spaces are fixed in code before tuning
  starts.

## 4. Metrics

Primary: **AUC-PR** (average precision). It is threshold-free and informative at 11–19%
prevalence. Also reported:

- MCC, ROC-AUC, precision, recall and F1 at the chosen threshold;
- Brier score and a reliability diagram (calibration);
- the prevalence baseline's values on every table, so each number can be read against chance.

**Threshold rule (fixed now):** the threshold that maximises F1 on the pooled out-of-fold
validation predictions of the selected configuration. It is then applied unchanged to the test
period.

**Calibration (fixed now):** Platt (sigmoid) scaling, fitted on the pooled out-of-fold
validation predictions and applied to test scores. SHAP explanations stay on the raw score
(ADR 0005). Isotonic calibration is a sensitivity analysis only.

## 5. Uncertainty and comparisons

- **95% confidence intervals:** percentile bootstrap over test issues, 2,000 resamples, seed 42,
  for every metric.
- **Model comparison:** paired bootstrap of the AUC-PR **difference**, XGBoost minus each
  baseline, on the same resamples. XGBoost "outperforms" a baseline only if the 95% CI of the
  difference excludes 0.
- **Per-project results:** reported with their own CIs. JRASERVER's test set is small (296),
  so its CIs will be wide; this is stated, not hidden.

## 6. Final evaluation (once)

1. Select each model type's configuration on validation (§3), then fit calibration and choose
   the threshold on validation (§4).
2. Retrain on all development data with the embargo.
3. Score the test period **once** and compute every metric and CI in §4–§5.
4. Report every result, including misses (CLAUDE.md §5.5). Extra runs on test, for whatever
   reason, are logged and disclosed.

## 7. Sensitivity analyses (stage 8, decided now)

1. Tolerance: 0 vs 1 vs 7 days (already separate models).
2. Per-project models compared with the pooled model.
3. Isotonic vs Platt calibration.
4. Leaving one project out of training.
5. Optional, if time allows: sprint-end deadlines (stage 1's second source) and weekly snapshots
   (label spec §6, option C).

### 7a. How the sensitivity analyses run (fixed 2026-10-24, before the final evaluation)

No sensitivity analysis re-tunes anything. Each refits the **selected pooled XGBoost
configuration** for that tolerance (`reports/stage5_models/selected_models.csv`), with the same
embargo rule, and is compared on **test-period AUC-PR** with a paired bootstrap (§5).

| # | Analysis | Exactly what is done |
|---|---|---|
| 1 | Tolerance | The three tolerances are separate models already; all metrics are reported for each. |
| 2 | Per-project vs pooled | For each project and tolerance, refit on that project's development rows only and score that project's test rows. Compare with the pooled model on the same rows. |
| 3 | Isotonic vs Platt | Fit isotonic regression on the pooled out-of-fold validation scores of the selected XGBoost configuration, and apply it to its test raw scores. Compare Brier score and ECE with Platt. |
| 4 | Leave one project out | For each project, refit on the other two projects' development rows and score the held-out project's test rows. Compare with the pooled model, which did see that project's history. |
| 5 | Sprint deadlines, weekly snapshots | **Not run** (optional; out of time). Reported as not done. |

**ECE** (expected calibration error): 10 equal-width probability bins; the mean of
\|mean predicted − observed late rate\| per bin, weighted by bin size. Reliability diagrams use
the same bins.

**Test-access log:** every run of the final evaluation appends its time, git commit and
purpose to `reports/stage8_final/test_access_log.csv`. Re-runs are disclosed in the
dissertation.

## 8. Explanations (summary; detailed in stage 6)

- **Additivity:** `|base_value + Σ SHAP − raw model output| ≤ 1e-5` for every stored test
  explanation. The count above 1e-6 (the original tolerance) is also reported (ADR 0006).
- **Traceability:** every text statement maps to one stored SHAP value.
- **Global importance:** mean |SHAP| over test predictions.

## 9. Explanation-quality measures (addendum)

Written on 27/11/2026, after the explanations were stored (stage 6) and after the final
evaluation (stage 8), but **before any of the measures below were computed**. They read the
stored explanations only. They retrain nothing and change no model, feature, threshold,
calibration or test-period result, so sections 2 to 7 are not affected.

**Data:** the stored TreeSHAP explanations of the three current XGBoost models (0, 1 and 7
days), 5,974 test-period issues each, 17,922 in all.

**Completeness.** For each explanation, the sum of |SHAP| over the statements shown to the
user divided by the sum of |SHAP| over all 36 contributions. Reported per tolerance as the
mean and the median with the 25th and 75th percentiles.

**Consistency.** For each issue with explanations at two tolerances (0 vs 1, 0 vs 7 and
1 vs 7 days): (a) the share of the five largest factors that the two explanations have in
common, and (b) whether the single largest factor is the same. Reported as the mean over
issues.

**Readability (proxy only).** The mean number of words and characters per statement over all
stored statements, with an example of the statement form. This describes length and wording.
It does not show whether people understand the statements.

**Reporting rules:** every result is reported as found, with no pass mark set afterwards. None
of them is used to change the model or the template.

**Not computed, with reasons:**
- *Stability* needs the model refitted with other random seeds and new explanations, which
  this study does not run.
- *Coherence (plausibility)* needs the literature column of the feature catalogue, which is
  incomplete, and it would show agreement with prior belief, not correctness.

Both are stated in the dissertation as further work.

## 10. Error analysis and recency check (addendum)

Written on 28/11/2026, after the final evaluation (stage 8) and after §9, but **before any of
the analyses below were run**. Sections 2 to 9 are not changed. No model is refitted for the
test period, no test-period issue is re-scored, and nothing below is used to change a model,
feature, threshold, calibration or template.

**10.1 Error analysis (test period, stored records only).**
*Data:* the stored `predictions` (test split, current XGBoost models) and `explanations`.
*Reported:* confusion counts (TP, FP, FN, TN), precision, recall, false-positive and
false-negative rates at the stored threshold, per tolerance, overall and per project; the ten
most confident false positives and ten most confident false negatives per tolerance with their
three largest SHAP factors; and how often each feature is the top factor among TP, FP, FN and
TN. *Status:* exploratory and descriptive. It shows where the model errs, not why, and it is
not causal. Script: `reports/stage9_supplementary/run_error_analysis.py`.

**10.2 Late-rate drift and recency check (development period only).**
*Question:* does the JRASERVER late rate drift over time, and would training on recent issues
only help that project? *Data:* development rows (snapshot before 2019-07-12); the test period
is never loaded into the comparison, and the function refuses a frame that contains it.
*Drift:* late rate and count per project and half-year. *Recency check:* in each of the four
validation folds of §2, a pooled XGBoost with default parameters is trained on (a) all earlier
rows known before the fold start and (b) only rows from the last 365 (and 730) days before the
fold start, and both are scored on that project's rows in the fold. Reported: AUC-PR of each
arm and the paired AUC-PR difference with a 95% bootstrap interval (§5). Folds with fewer than
20 validation rows or a single class are skipped and listed as skipped. *Rule:* the result is
reported as found, with no pass mark set afterwards. Whatever it shows, the final models stay
as they are (changing them would need a new protocol version and ADR). Script:
`reports/stage9_supplementary/run_recency_check.py`.

**10.3 Access log.** Every run of a stage 9 script appends its time, git commit, script and
the records read to `reports/stage9_supplementary/supplementary_access_log.csv`.

**10.4 Not done.** Stability across seeds (§9) and the 30-issue hand check
(`reports/stage6_explanations`) remain outstanding unless the group decides otherwise in a
later dated addendum.

## 11. Seed stability of the explanations (addendum)

Written on 28/11/2026, after §9 and §10 and **before the stability analysis was run**. It
completes the measure that §9 listed as not computed. Sections 2 to 10 are not changed. No
test-period issue is scored or explained, and nothing below is used to change a model, feature,
threshold, calibration or template.

**Question.** If the selected XGBoost model is retrained with another random seed, does the same
issue keep about the same explanation?

**Data.** Development rows only (snapshot before 2019-07-12). The last validation fold of §2
(fold 3). A fixed random sample of up to 2,000 of its issues (sampled with seed 42). The model is
trained on the rows known before that fold starts, so the explained issues are never in its
training data.

**Models.** The selected XGBoost parameters of each tolerance (0, 1 and 7 days) exactly as
committed in `reports/stage5_models/tuning_results.csv`. There is no new tuning. Each is retrained
with five seeds: 42, 43, 44, 45 and 46. The seed changes only the random parts of training (row
and column subsampling).

**Explanations.** TreeSHAP of the raw model output (log-odds), as in §8, for every sampled issue
under every seed.

**Measures.** For each issue, the mean over all ten seed pairs of: (a) the share of the five
largest factors (by |SHAP|) that the two models have in common, (b) whether the single largest
factor is the same, and (c) the Spearman correlation of |SHAP| over all 36 features. Reported per
tolerance as the mean and the 25th, 50th and 75th percentiles over issues. The AUC-PR of each
seed's model on the fold and its largest additivity gap are listed for context.

**Reporting rules.** Every result is reported as found, with no pass mark set afterwards.
The result describes sensitivity to the training seed only, not to small changes in the inputs,
and a development fold may differ from the test period. The final models and their stored
explanations are not changed. Script: `reports/stage9_supplementary/run_stability.py`
(`make stability`).

**Still not computed.** Coherence (plausibility) needs the literature column of the feature
catalogue (§9).

## 12. Plausibility of the explanations against the literature (addendum)

Written on 28/11/2026, after §9 to §11 and **before the plausibility analysis was run**. It
completes the last measure that §9 listed as not computed. Sections 2 to 11 are not changed. It
reads two committed files and nothing else: no model is refitted, no database is read and no
test-period issue is scored or explained. Nothing below is used to change a model, feature,
threshold, calibration or template.

**Question.** Does the model rely mostly on features that earlier studies also found useful for
predicting delay or resolution time?

**Evidence table.** `docs/literature/feature_evidence.csv`, built from the Feature evidence tab of
the group's literature workbook (Qudus). For each of the 36 features it holds the supporting
studies, their number, and how many of them used time-ordered validation. It is confirmed by
Qudus against the full texts and committed **before** the analysis is run. If it changes
afterwards, the analysis is rerun and both versions are reported. The three project indicators
(`project_JBIDE`, `project_FLINK`, `project_JRASERVER`) are set automatically, have no literature
to cite and are left out (33 features in scope).

**Grading rule (Rule A, fixed here).**
- *strong*: at least 3 supporting studies, at least 2 of them with time-ordered validation;
- *moderate*: at least 2 supporting studies (and not strong);
- *weak*: 1 supporting study;
- *none*: no supporting study.

The rule counts studies and does not weigh study quality or direction of effect. A stricter rule
(two independent teams, consistent direction, every study scoring 4 of 5) was considered and not
chosen, because the direction of effect is not reported in most studies. Only exact matches are
counted: a related but different measure (for example reporter reputation for creator history)
is noted in the workbook and not counted.

**Data.** The stored global importance of the three current XGBoost models (0, 1 and 7 days):
mean |SHAP| over the 5,974 test-period issues each
(`reports/stage6_explanations/feature_importance.csv`).

**Measures**, per tolerance, over the 33 in-scope features ranked by mean |SHAP|:
(a) among the ten most important features, how many are strong, strong or moderate, and none;
(b) the share of total mean |SHAP| that falls on strong features and on none features;
(c) the Spearman correlation between mean |SHAP| and the number of supporting studies.
The full ranking with grades is listed.

**Reporting rules.** Every result is reported as found, with no pass mark set afterwards.
Agreement with the literature shows consistency with earlier findings, not correctness: a
feature with no supporting study is not wrong, and several features were chosen for the catalogue
because earlier studies used them, which favours agreement. The literature covers issue
resolution and delay in other projects and settings. Script:
`reports/stage9_supplementary/run_plausibility.py` (`make plausibility`).

## 13. Recording the stage 9 results and a monotonicity measure (addendum)

Written on 29/11/2026, **after** the stage 9 scripts of §9 to §11 had been run on the original
database (access log, commit 8fa6001, 29/11/2026) and after their outputs had been read. This
addendum therefore does not claim to be written before the results. Sections 2 to 12 are not
changed, no model is refitted, no test-period issue is re-scored, and nothing here is used to
change a model, feature, threshold, calibration or template.

**13.1 Results recorded as found.** The error analysis (§10.1), the JRASERVER drift and recency
check (§10.2) and the seed stability (§11) were specified before they ran and are reported as found,
with no pass mark set afterwards. The stability run used a fixed sample of 500 development issues
on the last development fold and five seeds, not the 2,000 issues of the earlier default; the
dissertation reports the 500-issue run.

**13.2 Monotonicity (exploratory, not pre-registered).** *Data:* the stored explanations of the three
current XGBoost models. *Reported:* for each of the 36 features, the Spearman correlation between
the feature value and its SHAP contribution across the issues for which the value is known, per
tolerance, and a flag when the absolute correlation is at least 0.3 (the cut-off observed in the
output: the smallest flagged value is 0.316 and the largest unflagged value is 0.294). *Status:*
exploratory. It was added after seeing the other results, so it is **not** evidence of faithfulness
or plausibility and carries no pass mark. A feature whose contribution does not move steadily with
its value (for example one that acts through missingness or interacts with others) is not an error.
Output: `reports/stage9_supplementary/explanation_monotonicity.csv`, committed as produced by
the run of 29/11/2026 (commit 8fa6001). The function that computed it is not part of this
repository version, so the cut-off above is read from the output and is unconfirmed; the measure
cannot be regenerated from this repository until that function is added.

**13.3 Sensitivity of the plausibility result (post hoc).** Written on 29/11/2026 after the §12
run. (a) *Updated evidence table.* The literature workbook after the group's final coding differs
from the table committed for §12 in four features (`creator_past_issues` 4 to 5 studies,
`n_changes` 3 to 4, `n_components` 0 to 1, `priority_rank` 14 to 13). Rule A is applied to the
updated table (`docs/literature/feature_evidence_v2_final_coding.csv`) and both versions are
reported; the committed version stays the primary result. (b) *Specification rule.* The
project specification grades a feature strong only with at least two independent teams,
consistent direction, every study scoring 4 or more of 5 and one time-aware study. The same
importance values are compared with the grades of that rule taken from the workbook (column L).
Direction was coded for very few features, so no feature can be graded strong under it. Both analyses are exploratory,
set no pass mark, and do not replace the §12 result. Output:
`reports/stage9_supplementary/plausibility_summary_v2_final_coding.csv` and
`plausibility_sensitivity_spec_rule.csv` (computed with the §12 function and a short script
that is not part of this repository version).

## 14. Deletion fidelity of the explanations (addendum)

Written on 29/11/2026, **before the fidelity analysis was run**, and after the stage 9 results of §13
were read. It supplies the fidelity measure that the supervisor's note of 28/11/2026 asks for and
that §9 to §13 do not contain. Sections 2 to 13 are not changed. No test-period issue is scored or
explained, and nothing here is used to change a model, feature, threshold, calibration or template.

**Question.** Does deleting the features that TreeSHAP ranks highest for an issue move the model's
output more than deleting the same number of random features?

**Data.** Development rows only: the last validation fold of §2 and the selected XGBoost
configuration from `reports/stage5_models/tuning_results.csv`, trained on the rows known before the
fold starts (the setting of §11). A fixed random sample of 500 issues of the fold is explained.

**Measure.** For k = 1, 3 and 5, per issue: the k features with the largest absolute SHAP value are
"deleted" (set to the training median of that feature) and the absolute change in the model margin
is recorded. The same is done for k random features (20 draws per issue, averaged). Reported per
tolerance: the mean change for top-k features, the mean change for random features, their ratio, and
the share of issues for which the top-k change exceeds the random change.

**Status.** No pass mark is set before or after the run. A ratio above 1 and a share above one half
are the direction a faithful explanation should show; the values are reported as found. Replacing a
feature by its median is one of several possible ways to delete it, and it can create combinations
the model never saw, so the result is evidence about this definition only. Features that act through
missingness or interact with others can behave differently. Output:
`reports/stage9_supplementary/fidelity_summary.csv`; function `deletion_fidelity` in
`src/schedule_guard/evaluate/supplementary.py`; run with `make fidelity`.

## Change log

| Date | Section | Change | Reason | Record |
|---|---|---|---|---|
| 2026-10-24 | §7a | Added how sensitivity analyses run, the ECE definition and the test-access log (clarifies §7; written before any test metric) | — |
| 2026-10-24 | §8 | Additivity tolerance 1e-6 → 1e-5; counts at both reported | XGBoost's 32-bit arithmetic gives rounding gaps up to 1.9e-6. Measured before any explanation was stored or any test metric computed | ADR 0006 |
| 2026-11-27 | §9 | Added explanation-quality measures (completeness, consistency, readability proxy); stability and coherence not computed | Written after stage 6 and stage 8 but before any of the measures was computed. Reads stored explanations only | — |
| 2026-11-28 | §10 | Added error analysis and development-period recency check; stage 9 scripts and access log | Supervisor feedback asked for error analysis and a check of the JRASERVER late-rate drift. Written before any of it was run | ADR 0009 |
| 2026-11-28 | §11 | Added seed stability of the SHAP explanations on a development fold; stage 9 script `run_stability.py` | Supplies the stability measure that §9 listed as not computed (supervisor's evidence requirement). Written before it was run | ADR 0010 |
| 2026-11-28 | §12 | Added plausibility of the global SHAP importance against the literature evidence (Rule A grades); stage 9 script `run_plausibility.py` | Supplies the coherence measure that §9 listed as not computed (supervisor's evidence requirement). Rule and measures written before it was run | ADR 0011 |
| 2026-11-29 | §13 | Recorded stage 9 results as found; added exploratory monotonicity measure | Written **after** the stage 9 runs and after their outputs were read, so not pre-registered; supervisor evidence requirement | ADR 0012 |
| 2026-11-29 | §13.3 | Added sensitivity analyses of the plausibility result (updated evidence table; specification grading rule) | Written after the §12 run; exploratory; specification grades evidence by direction and quality | ADR 0012 |
| 2026-11-29 | §14 | Added deletion fidelity of the SHAP explanations on a development fold; stage 9 script `run_fidelity.py` | Supplies the fidelity measure requested in the supervisor's note of 28/11/2026. Written before it was run | ADR 0013 |
