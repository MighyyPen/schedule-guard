# Stage 8 — Final evaluation

**Result:** the test period (5,974 issues committed on or after 2019-07-12) was scored **once**
(`reports/stage8_final/test_access_log.csv`: commit `232b37e`), following the evaluation
protocol as committed beforehand.

- **Signal:** XGBoost predicts lateness clearly better than chance at every tolerance.
- **Against the baselines:** it does **not** significantly outperform logistic regression at
  any tolerance. It beats random forest only at 0 days.
- **By project:** the signal is real for JBIDE, modest for FLINK, and fails for JRASERVER.

All numbers below come from the CSVs in `reports/stage8_final/`. 95% CIs are percentile
bootstrap intervals over 2,000 paired resamples (seed 42).

## RQ1 — How accurately can lateness be predicted?

Test period, all projects. AUC-PR is the primary metric (protocol §4); thresholds were fixed on
validation (F1 rule) and not changed.

| Tolerance | Late share | XGBoost AUC-PR | Log. regression | Random forest | Prevalence |
|---|---:|---|---|---|---|
| 0 days | 12.8% | **0.226** [0.203, 0.254] | 0.209 [0.191, 0.234] | 0.213 [0.191, 0.240] | 0.128 |
| 1 day | 12.1% | **0.205** [0.183, 0.232] | 0.189 [0.172, 0.213] | 0.205 [0.183, 0.232] | 0.121 |
| 7 days | 10.2% | **0.172** [0.153, 0.196] | 0.158 [0.142, 0.180] | 0.167 [0.148, 0.192] | 0.102 |

XGBoost at 0 days: ROC-AUC 0.657 [0.637, 0.677], MCC 0.165 [0.137, 0.192], F1 0.296, precision
0.220 and recall 0.454. All metrics, models and tolerances are in `test_metrics.csv`.

**Pre-registered comparison** (paired AUC-PR difference, XGBoost minus baseline; protocol §5:
"outperforms" only if the 95% CI excludes 0):

| Tolerance | vs logistic regression | vs random forest | vs prevalence |
|---|---|---|---|
| 0 days | +0.017 [−0.002, 0.036], not shown | **+0.014 [0.001, 0.026]**, better | **+0.099 [0.079, 0.123]**, better |
| 1 day | +0.016 [−0.002, 0.034], not shown | +0.000 [−0.008, 0.008], not shown | **+0.085 [0.066, 0.108]**, better |
| 7 days | +0.014 [−0.002, 0.030], not shown | +0.004 [−0.005, 0.014], not shown | **+0.070 [0.053, 0.092]**, better |

**Reading:** the features carry real but modest signal. At its threshold, the model predicting
at the moment of commitment raises precision from the 12.8% base rate to 22.0% (1.7×). The extra complexity of XGBoost buys little
over a regularised linear model.

**Lower than validation:** test AUC-PR is below the validation estimate (0.302 at 0 days)
because the test period has fewer late issues (12.8% vs ~17%), and because a best-of-50
validation score is optimistic (stage 5 note).

### By project (0 days, AUC-PR [95% CI])

| Project | Test issues (late) | XGBoost | Log. regression | Random forest | Prevalence |
|---|---|---|---|---|---|
| FLINK | 4,753 (480) | 0.151 [0.133, 0.176] | 0.150 | 0.147 | 0.101 |
| JBIDE | 925 (182) | 0.370 [0.312, 0.442] | 0.340 | 0.389 | 0.197 |
| JRASERVER | 296 (100) | 0.366 [0.298, 0.455] | **0.452** | 0.322 | 0.338 |

- **FLINK** is 80% of the test period, so it dominates the pooled figure. XGBoost beats
  prevalence there (+0.050 [0.035, 0.073]) but not the other models.
- **JBIDE** shows the clearest signal (+0.173 over prevalence [0.126, 0.239]).
- **JRASERVER is a miss.** XGBoost does not beat prevalence at 0 days (+0.028 [−0.015,
  0.101]). Logistic regression is significantly better than XGBoost there (−0.086 [−0.165,
  −0.008]). At 1 and 7 days XGBoost scores **below** prevalence (0.235 vs 0.280; 0.097 vs
  0.122): its ranking for this project runs the wrong way. The sensitivity analysis below
  suggests why.

### Calibration

XGBoost is the best calibrated model (ECE 0.018 at 0 days vs 0.043 logistic regression, 0.028
random forest; Brier 0.107 vs prevalence 0.114). Reliability data: `reliability.csv`; chart:
`figures/reliability.html`.

ECE is biased upward under bootstrap resampling, so its CIs can sit slightly above the point
estimate (documented in `evaluate/metrics.py`).

## RQ2 — Which features contribute most?

Mean |SHAP| over the test period (`reports/stage6_explanations/feature_importance.csv`). The
top three are the same at every tolerance:

1. open issues in the project at commitment;
2. the assignee's past late share;
3. the share of the committed release already resolved.

These describe what the model relies on, not what causes delays (CLAUDE.md §5.6).

## RQ3 — How are the factors identified and communicated?

- **Identification:** exact TreeSHAP for every test prediction.
- **Communication:** a fixed template turns the 5 largest contributions into sentences in the
  prototype.
- **Faithfulness:**
  - additivity holds within 1e-5 for all 17,922 explanations, and 145 (0.8%) exceed the
    original 1e-6 through XGBoost's 32-bit rounding (ADR 0006);
  - all 89,610 statements trace to a stored SHAP value;
  - displayed values equal stored values in the app (stage 7).

## RQ4 — Do explanations improve understanding?

**Not evaluated by this artefact.** It needs a study with people, and CLAUDE.md §11 rules out
human participants in testing. The prototype and the hand-check list
(`reports/stage7_app/hand_check_list.csv`) are ready for whatever evaluation the group runs.

## Sensitivity analyses (protocol §7a)

| # | Analysis | Finding |
|---|---|---|
| 1 | Tolerance 0 / 1 / 7 days | The signal weakens as the tolerance widens (AUC-PR 0.226 → 0.205 → 0.172, with the base rate also falling). Conclusions do not change. |
| 2 | Per-project model vs pooled | Training on a project's own data alone is no better than pooling for any project. It is worse for JRASERVER at 0 days (−0.076 [−0.127, −0.039]) and FLINK at 7 days. Pooling does not hurt. |
| 3 | Isotonic vs Platt | No gain: Brier is equal (0.107 vs 0.107 at 0 days), ECE is similar, and AUC-PR is slightly lower with isotonic (its ties). Platt stays. |
| 4 | Leave one project out | **JBIDE** collapses without its own history (0.154 vs 0.370), so project-specific history matters. **JRASERVER** does better *without* its own history at every tolerance (0 days: 0.565 vs 0.366, +0.199 [0.119, 0.271]). Its older patterns (2002–2019) appear not to hold in 2019–2021, which fits the below-chance result above. |
| 5 | Sprint deadlines, weekly snapshots | Not run (optional; protocol §7a). |

## Threats to validity (for the discussion chapter)

- **Labelled subset only:** only completed issues given a fix version before resolution are
  labelled (12–58% of issues per project). Results apply to planned work.
- **FLINK dominates the test period** (80%), so the pooled numbers mostly describe FLINK.
- **Small samples:** JRASERVER has 296 test issues, and only 36 are late at 7 days. Its CIs are
  wide.
- **Drift:** the JRASERVER results suggest that patterns change over long histories (data from
  2002). A recency window was not tested.
- **Early snapshot:** predictions are made at commitment, often at creation, so little issue
  history is available.
- **Final release dates:** these come from the January 2022 crawl. They are used only in the
  label, never as features (ADR 0003).

## Reproducibility (CLAUDE.md §9)

A **fresh clone** of commit `8c36fdd` from GitHub was rebuilt from raw data into an **empty**
MongoDB on another port, using `make db-init` and `make reproduce`
(`reports/stage8_final/rebuild_run.log`; 37 minutes). It was then compared value by value with
the original (`compare_rebuild.py` → `rebuild_check.txt`):

| Output | Result |
|---|---|
| Labels (29,826) | identical |
| Current model versions (12) | identical |
| Predictions: XGBoost, logistic regression, prevalence (9 models × 15,515) | **bit-identical** |
| Predictions: random forest (3 models × 15,515) | numerically identical: max \|diff\| 4.4e-16, 0 decisions changed, same thresholds and test AUC-PR |
| Explanations (17,922) | identical |
| Feature importance (108 rows) | identical |

The random forest's last-bit differences come from scikit-learn summing tree probabilities
across threads (`n_jobs > 1`) in a run-dependent order. No reported number changes.

**What this check did not cover**, disclosed for the hand-over:

- **The dataset was not downloaded again.** The clone was linked to the existing, MD5-verified
  zip; re-downloading takes many hours on this connection.
- **The Python environment was shared.** It was not reinstalled, for lack of disk space. The
  clone ran its own checked-out code through `PYTHONPATH`, which was checked. Installing the
  locked environment on a clean machine is instead shown by CI, which installs
  `requirements.lock` on a fresh Ubuntu runner and passes every test on every push.
- **One operating system:** the rebuild ran on macOS. A rebuild on a second machine by a group
  member, from `make setup` with a fresh dataset download, would close both gaps.

## How it was run

- **Code committed first:** the evaluation code (`232b37e`) was committed and exercised end to
  end on synthetic data before the real run. The protocol details for §7a were committed
  earlier (`770e5fe`).
- **One run:** `reports/stage8_final/run_final_evaluation.py` was run once (358 s). The
  test-access log has one entry.
- **Figures:** `figures/*.html` are Altair charts (precision-recall curves, reliability,
  comparisons, importance), with their data in the CSVs alongside.

Maintained by Group 11
