# Hand-over pack — Group 11

> **Draft — awaiting group review.** Prepared for Group 11 (Harrison, Qudus, Marvel, Sayo and Oluwayemi), with drafting assistance from Claude (AI), on 2026-10-29. State at hand-over: all 8 stages done. The test period was evaluated **once**
> (2026-10-24, commit `232b37e`), and the prototype is frozen (fixes only). `make lint` and
> `make test` pass (293 passed, 0 skipped, 2026-10-29).

Read [`CLAUDE.md`](../CLAUDE.md) §5 (research rules) before touching anything. The short version:
no leakage, time-ordered splits only, and **do not re-score the test period**. Do not re-tune,
and do not change a model, threshold, metric or the field contract.

## 1. Rebuild on your own machine

Prerequisites (details in the [README](../README.md#prerequisites)): Python 3.11+, `make`,
`git`, MongoDB 8.2 server binaries (not running), and about 10 GB free disk.

```bash
git clone https://github.com/blessingsunday1995/Schedule_Guard.git schedule-guard
cd schedule-guard
make setup        # .venv + the exact locked dependency set (requirements.lock)
make data         # Public Jira Dataset, 5.8 GB, resumable, MD5-checked → data/raw/
make db-init      # starts the project MongoDB (127.0.0.1:27018, auth on), writes .env
make reproduce    # import → clean → label → features → train → explain → store (~40–60 min)
make lint && make test
```

`make db-init` also creates the integration-test user `sg_test` and writes `MONGO_TEST_URI`, so
`make test` runs the integration tests. If any are reported as *skipped*, treat that as a failure
and check `.env`.

To look at the app: `make db-app-user` (once), then `make app` → http://localhost:8501.

**Do not run `reports/stage8_final/run_final_evaluation.py`.** It scores the test period and appends to `test_access_log.csv`. That has been
done once, as the protocol requires. Any further run needs Blessing's agreement first, and must
be logged with a purpose of "reproducibility check".

### 1.1 Check your rebuild matches

**Quick check (no other database needed).** `make reproduce` rewrites the committed report
CSVs for stages 2–6. None of them contains a timestamp, so a faithful rebuild leaves git clean:

```bash
git status --short reports/     # expect no output
git diff --stat reports/        # any line here is a difference to investigate
```

This covers the exclusion report, labels summary, feature summary, tuning and selected models
(including the model version hashes), and explanation summary and feature importance.

**Full value-by-value check** with `reports/stage8_final/compare_rebuild.py`. It compares two
live databases (labels, model versions, every prediction, every explanation, feature importance)
and writes `rebuild_check.txt`:

```bash
.venv/bin/python reports/stage8_final/compare_rebuild.py <original .env> <rebuilt .env>
```

Both databases must be reachable from one machine. Blessing's original runs on 127.0.0.1 of Blessing's machine, so
either:

- run it on Blessing's machine, with the rebuild done there into a second, empty instance on
  another port (`SG_MONGO_PORT`). This is how the stage 8 check was done
  (`reports/stage8_final/rebuild_run.log`, 37 minutes); or
- ask Blessing for a `mongodump` of the `labels`, `models`, `predictions`, `explanations` and
  `feature_importance` collections, shared **outside git** (it is data). Restore it into a second
  local instance and point a second `.env` at it.

Expected result: `differences: 0`. The random forest is "numerically identical" (last-bit noise
≤ 4.4e-16, 0 decision flips); everything else is bit-identical.

**Why a second machine still matters:** the stage 8 rebuild reused the downloaded zip and the
Python environment, on macOS only (see the stage 8 note, "What this check did not cover"). A
group member's `make setup` + `make data` rebuild on another machine closes both gaps. Record the
result (OS, date, commit, `differences:` line) in `docs/stage_notes/stage8_final.md`.

## 2. What each stage produced

| # | Stage | Main outputs | Note |
|---|---|---|---|
| 1 | Data feasibility | `reports/stage1_feasibility/project_feasibility.csv`, `repo_summary.csv`, `fix_version_label_check.csv`; ADR 0003 | [stage1](stage_notes/stage1_feasibility.md) |
| 2 | Import, clean, schema | Clean collections (100,010 issues); `reports/stage2_clean/exclusion_report.csv`, `data_quality.csv`; `docs/data_model.md`; ADR 0004 | [stage2](stage_notes/stage2_import_clean.md) |
| 3 | Late label | 29,826 labels; `reports/stage3_labels/label_summary.csv`, full exclusion waterfall, stage 1 cross-check; `docs/label_spec.md`; ADR 0005 | [stage3](stage_notes/stage3_label.md) |
| 4 | Features + interim model | 36 leakage-tested features (`docs/feature_catalogue.md`); `reports/stage4_features/`, `reports/stage4_interim/`; `docs/evaluation_protocol.md` committed before training | [stage4](stage_notes/stage4_features_interim.md) |
| 5 | Tuned models | 12 models, 186,180 stored predictions; `reports/stage5_models/selected_models.csv`, `tuning_results.csv` | [stage5](stage_notes/stage5_models.md) |
| 6 | Explanations | 17,922 TreeSHAP explanations, 89,610 statements; `reports/stage6_explanations/`; ADR 0006 | [stage6](stage_notes/stage6_explanations.md) |
| 7 | Streamlit app | 3 views, read-only user; `reports/stage7_app/response_times.csv`, `real_app_check.txt`, `hand_check_list.csv`; ADR 0007 | [stage7](stage_notes/stage7_app.md) |
| 8 | Final evaluation | `reports/stage8_final/*.csv`, `figures/*.html`, `test_access_log.csv`, `rebuild_check.txt`; `docs/architecture/pipeline.md` | [stage8](stage_notes/stage8_final.md) |

## 3. Where every dissertation number comes from

Every number is in a committed file, and every file names the script that made it. Never type a
number into the dissertation from memory or from a chat; copy it from the file.

| Numbers | File | Made by |
|---|---|---|
| Projects screened, coverage, class balance per project | `reports/stage1_feasibility/project_feasibility.csv`, `repo_summary.csv` | `reports/stage1_feasibility/make_feasibility_report.py` (`make feasibility`) |
| Fix-version label validity check | `reports/stage1_feasibility/fix_version_label_check.csv` | `reports/stage1_feasibility/validate_fix_version_label.py` |
| Records imported / dropped, exclusion rate | `reports/stage2_clean/exclusion_report.csv`, `data_quality.csv` | `make reproduce` (`pipeline.py`, from `clean/report.py`) |
| Labelled issues, late share per tolerance, full waterfall | `reports/stage3_labels/label_summary.csv`, `exclusion_report.csv` | `make reproduce` (`pipeline.py`) |
| Label agreement with stage 1 | `reports/stage3_labels/cross_check_stage1.txt` | `reports/stage3_labels/cross_check_stage1.py` |
| Feature distributions, missingness | `reports/stage4_features/feature_summary.csv` | `make reproduce` (`pipeline.py`) |
| Interim (default-parameter) validation results | `reports/stage4_interim/*.csv` | `reports/stage4_interim/run_interim.py` |
| Tuning grid, selected configuration, validation AUC-PR, thresholds | `reports/stage5_models/tuning_results.csv`, `selected_models.csv` | `make reproduce` (`pipeline.py`) |
| Additivity errors, traceability | `reports/stage6_explanations/explanation_summary.csv`, `verification.txt` | `make reproduce` (`pipeline.py`); `verification.txt` by `reports/stage6_explanations/verify_explanations.py` |
| Global importance (mean \|SHAP\|), RQ2 | `reports/stage6_explanations/feature_importance.csv` | `make reproduce` (`pipeline.py`) |
| p95 response times at 1k/10k/100k | `reports/stage7_app/response_times.csv` | `make test-perf` (`tests/perf/`) |
| Displayed = stored on 30 real issues | `reports/stage7_app/real_app_check.txt` | `reports/stage7_app/check_real_app.py` |
| Test metrics with CIs (RQ1), per project | `reports/stage8_final/test_metrics.csv` | `reports/stage8_final/run_final_evaluation.py` (run once) |
| Paired comparisons (XGBoost vs baselines) | `reports/stage8_final/comparisons.csv` | same |
| Precision-recall curves, calibration | `reports/stage8_final/pr_curves.csv`, `reliability.csv` | same |
| Sensitivity analyses 1–4 | `reports/stage8_final/sensitivity_projects.csv`, `sensitivity_calibration.csv` | same |
| Figures | `reports/stage8_final/figures/*.html` (data in the CSVs alongside) | same |
| Test-period access record | `reports/stage8_final/test_access_log.csv` | same (appends one row per run) |
| Rebuild reproducibility | `reports/stage8_final/rebuild_check.txt`, `rebuild_run.log` | `reports/stage8_final/compare_rebuild.py` |

A chapter-by-chapter map is in [`docs/dissertation_map.md`](dissertation_map.md).

## 4. Still owed by the group

| Item | Owner | State | What is needed |
|---|---|---|---|
| Review of the evaluation protocol | Oluwayemi | Draft by Claude, committed before results | Read; confirm or raise issues. Changes now go in its change log as an ADR, not as edits to settled rules (§5.4) |
| Review of the feature catalogue + literature column | Qudus | Draft by Claude; literature column empty | Fill the literature source for each of the 36 features (checked sources only) |
| MoSCoW requirements | Group | Not started | Drafted from the built system, or written by the group |
| Data-governance statement | Group | Not started | Licence (CC BY 4.0, ADR 0003), anonymisation (ADR 0007), storage, retention |
| Ethics confirmation | Group | Not started | Confirm that no participants are involved. **If RQ4 option (a) is chosen**, a full UWS ethics application is needed instead ([`docs/rq4_options.md`](rq4_options.md)) |
| RQ4 decision | Group + supervisor | Options drafted | Choose (a), (b) or both ([`docs/rq4_options.md`](rq4_options.md)) |
| 30-issue hand check | Any group member | List ready, unfilled | Fill `checked_by` and `matches` in `reports/stage7_app/hand_check_list.csv` by hand |
| Second-machine rebuild | Any group member | Not done | §1 above |
| GitHub collaborator access | Blessing to invite; members to accept | Not done | Access to `blessingsunday1995/Schedule_Guard` |
| Meeting brief | Group | Not reachable | The brief (the top-priority source in CLAUDE.md §1) is a Claude Doc that is not shared with Claude's account. Share it, or confirm the copy the group holds is final |

## Stage 9 — supplementary analyses (added 2026-11-28)

`reports/stage9_supplementary/` holds the error analysis, §9 explanation-quality measures, the
JRASERVER recency check, seed stability (§11) and `make report-tables`. See its README and `docs/decisions/0009-*`.
Paste `docs/evaluation_protocol.md (section 10)` into `docs/evaluation_protocol.md` (after §9) and
commit it **before** running the scripts.
