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

### Change-log row to add

| 2026-11-28 | §10 | Added error analysis and development-period recency check; stage 9 scripts and access log | Supervisor feedback asked for error analysis and a check of the JRASERVER late-rate drift. Written before any of it was run | ADR 0009 |
