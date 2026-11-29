# Dissertation map — Chapters 3–7

> **Draft — awaiting group review.** Prepared for Group 11 (Harrison, Qudus, Marvel, Sayo and Oluwayemi), with drafting assistance from Claude (AI), on 2026-10-29. The chapter structure follows
> `Schedule_Guard_MSc_Project_Specification.pdf` §14. This map points to where content and numbers
> already live. It adds no new results. Copy numbers from the files named here, never from memory
> (`docs/handover.md` §3 lists the script behind each file). Chapters 1, 2 and 8 depend mostly on
> the literature review and are not mapped.

Paths are relative to the repository root. "Note" means `docs/stage_notes/`; "ADR" means
`docs/decisions/`.

## Chapter 3 — Research methodology

| Section (suggested) | Source |
|---|---|
| Design-and-evaluation approach; artefact as research instrument | Spec §8; `CLAUDE.md` §1–§2; `docs/architecture/pipeline.md` § Pipeline |
| Research rules (no leakage, time-ordered splits, untouched test period, protocol fixed before results) | `CLAUDE.md` §5; `docs/evaluation_protocol.md` §2, §6 and its change log |
| Dataset choice and licence (Public Jira Dataset, CC BY 4.0; TAWOS not needed) | ADR 0003; Note stage1 § Results; `reports/stage1_feasibility/project_feasibility.csv`, `repo_summary.csv` |
| Target definition (late at 0/1/7-day tolerance against first fix version) | `docs/label_spec.md` §1–§3; ADR 0003 (deadline source); `reports/stage1_feasibility/fix_version_label_check.csv` |
| Prediction snapshot at commitment; one model per tolerance; calibrated display | ADR 0005; `docs/label_spec.md` §6 |
| Models compared and why | `docs/evaluation_protocol.md` §3; ADR 0001 |
| Metrics, CIs, decision rule for "outperforms" | `docs/evaluation_protocol.md` §4–§5 |
| Sensitivity analyses, fixed before results | `docs/evaluation_protocol.md` §7, §7a (committed `770e5fe`, before the final run) |
| Explanation method and faithfulness criteria | `docs/evaluation_protocol.md` §8; ADR 0006 |
| Evaluation of the prototype (accessibility, responsiveness, displayed = stored) | `CLAUDE.md` §8–§9; Note stage7 § How it was tested |
| RQ4 approach | `docs/rq4_options.md` (**decision pending**: user study vs analytical evaluation) |
| Reproducibility (seed 42, lock file, versioned outputs) | ADR 0002; `src/schedule_guard/config.py`; Note stage8 § Reproducibility |
| Ethics and data governance (no participants; anonymised ids; no personal data) | `CLAUDE.md` §11; ADR 0007; **data-governance statement and ethics confirmation still owed** (`docs/handover.md` §4) |

## Chapter 4 — Dataset preparation, feature engineering and model development

| Section (suggested) | Source |
|---|---|
| Feasibility screen (projects, deadline coverage, class balance) | Note stage1; `reports/stage1_feasibility/project_feasibility.csv` |
| Import and storage (streaming, project-only MongoDB, JSON Schema) | Note stage2 § What was built; ADR 0004; `docs/data_model.md` |
| Cleaning and exclusion rate (2 of 100,012 dropped) | Note stage2 § Results; `reports/stage2_clean/exclusion_report.csv`, `data_quality.csv` |
| Labelling and the full exclusion waterfall (29,826 labelled; late share 17.0 / 16.1 / 14.4%) | Note stage3; `docs/label_spec.md` §2, §4; `reports/stage3_labels/exclusion_report.csv`, `label_summary.csv` |
| Label verification against stage 1 | `docs/label_spec.md` §5; `reports/stage3_labels/cross_check_stage1.txt` |
| The 36 features, snapshot rules, missing values | `docs/feature_catalogue.md` (**literature column owed by the group**); `reports/stage4_features/feature_summary.csv` |
| Leakage prevention and its tests | `docs/architecture/pipeline.md` § Where leakage is prevented; Note stage4 § Tests; `tests/leakage/` |
| Interim default-parameter models | Note stage4 § Per project; `reports/stage4_interim/*.csv` |
| Time-ordered folds, embargo, held-out test period | `docs/evaluation_protocol.md` §2; `tests/leakage/test_splits.py` |
| Tuning, selection, calibration, thresholds | Note stage5 § Validation results, § What was built; `reports/stage5_models/tuning_results.csv`, `selected_models.csv` |
| Problems met and fixed while building | Note stage1–5 § Limitations / Issues found and fixed |

## Chapter 5 — Explainable AI implementation and Schedule Guard system

| Section (suggested) | Source |
|---|---|
| System architecture and data flow | `docs/architecture/pipeline.md` (diagrams); `CLAUDE.md` §2 |
| Prediction/explanation field contract | `docs/data_model.md` § Prediction and explanation contract; ADR 0005 |
| TreeSHAP on the log-odds score; additivity tolerance | Note stage6 § What was built; ADR 0006; `src/schedule_guard/explain/shap_values.py` |
| Rule-based text template (no free text, "contributed to" wording) | `src/schedule_guard/explain/template.py` (`tmpl-v1`); Note stage6 |
| Additivity and traceability results (17,922 explanations; 89,610 statements) | Note stage6 § How it was tested; `reports/stage6_explanations/explanation_summary.csv`, `verification.txt` |
| Global importance | `reports/stage6_explanations/feature_importance.csv`; `reports/stage8_final/figures/importance.html` |
| The prototype's three views and limitations notice | Note stage7 § The three views; `app/main.py`; `src/schedule_guard/app_view.py` (notice text) |
| Read-only design, anonymised ids | Note stage7 § How read-only and accessible are ensured; ADR 0007 |
| Accessibility (WCAG 2.2 AA, keyboard use) | Note stage7 § How it was tested; `tests/app/` |
| Screenshots | **Not yet captured.** Take them from `make app`; the hand-check issues give fixed examples |

## Chapter 6 — Evaluation and results

| Section (suggested) | Source |
|---|---|
| RQ1: test-period performance, all models and tolerances, with CIs | Note stage8 § RQ1; `reports/stage8_final/test_metrics.csv` |
| RQ1: pre-registered comparisons (XGBoost vs baselines) | Note stage8 § RQ1; `reports/stage8_final/comparisons.csv`; `figures/comparisons.html` |
| RQ1: precision-recall curves | `reports/stage8_final/pr_curves.csv`; `figures/pr_curves.html` |
| RQ1: per-project results (JRASERVER miss) | Note stage8 § By project; `test_metrics.csv` |
| RQ1: calibration (ECE, Brier, reliability) | Note stage8 § Calibration; `reports/stage8_final/reliability.csv`; `figures/reliability.html` |
| Validation vs test gap | Note stage8 § RQ1 ("Lower than validation"); Note stage5 § Validation results |
| RQ2: most influential features | Note stage8 § RQ2; `reports/stage6_explanations/feature_importance.csv`; `figures/importance.html` |
| RQ3: identification and communication of factors; faithfulness | Note stage8 § RQ3; Note stage6; `reports/stage6_explanations/verification.txt` |
| RQ4 | Note stage8 § RQ4 (not evaluated); `docs/rq4_options.md` (**pending decision**). Results go here once a chosen option is run |
| Sensitivity analyses 1–4 | Note stage8 § Sensitivity analyses; `reports/stage8_final/sensitivity_projects.csv`, `sensitivity_calibration.csv` |
| Prototype: displayed = stored | Note stage7; `reports/stage7_app/real_app_check.txt` (30/30 automated); `hand_check_list.csv` (**hand check pending**) |
| Prototype: responsiveness (p95 at 1k/10k/100k) | Note stage7 § Response time; `reports/stage7_app/response_times.csv` |
| Reproducibility | Note stage8 § Reproducibility; `reports/stage8_final/rebuild_check.txt`, `rebuild_run.log` |
| Test-period accessed once | `reports/stage8_final/test_access_log.csv` |

## Chapter 7 — Discussion, limitations and implications

| Section (suggested) | Source |
|---|---|
| What the results mean: real but modest signal; complexity buys little over logistic regression | Note stage8 (opening summary and RQ1 "Reading") |
| Project differences: JBIDE clear, FLINK modest, JRASERVER fails | Note stage8 § By project; sensitivity 2 and 4 |
| Correlation, not causation (features "contributed to" predictions) | `CLAUDE.md` §5.6; Spec §10; Note stage8 § RQ2; limitations notice in `app_view.py` |
| Explanation limits: log-odds scale, missingness contributions | `docs/rq4_options.md` §3 ("Known weaknesses"); `SCALE_NOTE` in `src/schedule_guard/app_view.py` |
| **Threats to validity** | Note stage8 § Threats to validity: labelled subset only (12–58% of issues per project, planned work only); FLINK is 80% of the test period; small samples (JRASERVER 296 test issues, 36 late at 7 days); drift (JRASERVER data from 2002, no recency window tested); early snapshot at commitment; final release dates from the January 2022 crawl (label only, ADR 0003) |
| Limits of the reproducibility check | Note stage8 § Reproducibility, "What this check did not cover" (no re-download, shared environment, macOS only) |
| Stage-level limitations | Note stage1–7 § Limitations / Issues found and fixed / Decisions, issues and limitations |
| Sensitivity analysis not run (sprint deadlines, weekly snapshots) | Note stage8 § Sensitivity analyses, row 5 |
| Implications for project managers; future work | To be written. Draw on the per-project findings, drift (recency window), RQ4 outcome |

## Gaps before the chapters can be finished

- RQ4 decision and, if run, its results (`docs/rq4_options.md`).
- Literature column of the feature catalogue (Ch. 4), and checked citations for XAI-evaluation
  criteria (Ch. 3, 6).
- Data-governance statement and ethics confirmation (Ch. 3).
- The 30-issue hand check (Ch. 6).
- App screenshots (Ch. 5).
- Second-machine rebuild, to strengthen the reproducibility claim (Ch. 6–7).
