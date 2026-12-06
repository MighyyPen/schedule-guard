# Stage 5 — Tuned models and stored predictions

**Result:** 12 models (XGBoost, logistic regression, random forest and prevalence, at 0, 1 and
7 days) were tuned, selected, calibrated and refitted exactly as the evaluation protocol fixes.
186,180 predictions are stored under the approved field contract: 9,541 validation and 5,974
test per model. `make reproduce` now runs import → clean → label → features → train. **No
test-period metric has been computed:** that is the single final evaluation in stage 8
(protocol §6).

## Validation results (`reports/stage5_models/selected_models.csv`)

Mean AUC-PR of the selected configuration over the 4 time-ordered validation folds (± sd):

| Model | 0 days | 1 day | 7 days |
|---|---:|---:|---:|
| XGBoost | 0.302 ± 0.041 | 0.286 ± 0.036 | 0.250 ± 0.034 |
| Random forest | 0.291 ± 0.041 | 0.275 ± 0.039 | 0.245 ± 0.038 |
| Logistic regression | 0.254 ± 0.034 | 0.243 ± 0.033 | 0.214 ± 0.026 |
| Prevalence | 0.172 ± 0.028 | 0.160 ± 0.025 | 0.142 ± 0.028 |

- **Tuning:** it lifted XGBoost from the stage 4 defaults (0.251 at 0 days) to 0.302.
- **No winner yet:** XGBoost and random forest differ by about 0.01, far inside the
  fold-to-fold spread. The paired bootstrap on the test period decides between them
  (protocol §5).
- **Optimistic scores:** each is the best of 50 configurations on the same folds. The median
  configuration is lower (`tuning_results.csv`).
- **Thresholds** (F1-maximising, on calibrated validation scores) are 0.15–0.18 for every
  model. They sit at about the late rate, as expected when positives are 14–17% of cases.

## What was built

| Component | Purpose |
|---|---|
| `models/search.py` | 50 seeded configurations per model type, the same at every tolerance; committed before any tuning (`12879f1`). |
| `models/calibrate.py` | Raw log-odds scores (XGBoost margin = what TreeSHAP explains), Platt scaling, the F1 threshold rule. |
| `models/train.py` | Search on 4 embargoed time-ordered folds, select by mean AUC-PR, calibrate and threshold on pooled out-of-fold scores, refit on the 23,348 development rows whose outcome was known before the cutoff. Deterministic model versions; cached searches. |
| `models/store.py` | Model files in `data/models/` (gitignored); `models` metadata with a `current` flag; `predictions` for validation (out-of-fold) and test rows. |
| `models/display.py` | Anonymised `<project>-<6 hex>` display ids. |

Run time: 58 minutes for the full search, then 18 seconds for a re-run with cached searches.

## How it was tested

- **Test period cannot influence any choice:** flipping every test-period label and
  scrambling every test-period feature leaves every selected configuration, calibration,
  threshold, CV score and model version identical. A control shows the same poisoning *does*
  change results when those rows are inside development
  (`tests/leakage/test_training_ignores_test.py`).
- **Units:** search spaces are deterministic and within bounds, XGBoost raw score = margin,
  Platt recovers known parameters and is monotonic, the F1 rule picks the best cut, display ids
  are stable and hide the key, and the prevalence baseline equals the training late rate.
- **Integration:** stored predictions and models pass their strict validators; a re-run
  replaces them rather than duplicating.
- **Real data:** all 12 models are `current`, each with 9,541 validation and 5,974 test
  predictions. For 30 random test predictions per model, the probability recomputed from the
  saved model file matched the stored value (maximum difference 1.1e-16).
- **Totals:** `make test`: 182 passed.

## Issues found and fixed

- **Prevalence baseline:** it was at first Platt-calibrated. Its out-of-fold score has one
  value per fold, and the fit through those points extrapolated (a = −13.5), giving a test
  probability near 0.27 instead of the training late rate (0.177). It is now left
  uncalibrated, as the protocol defines it (`787f239`). This was found before any test metric
  was computed.
- **Hidden package:** `src/schedule_guard/models/` had been excluded by a `.gitignore` rule
  meant for model binaries. The rule is now anchored to the repository root (`d300942`).

## Limitations

- **Calibration on reused scores:** calibration and thresholds are fitted on the same
  out-of-fold scores used to select the configuration, which is mildly optimistic. The test
  period gives the unbiased estimate.
- **Model versions ignore code changes:** they hash inputs (type, parameters, features,
  label, seed, training rows), not code. A code change that alters outputs with the same
  inputs (as with the prevalence fix) keeps the version string. Each `models` document
  records `git_commit` to tell such runs apart.

Maintained by Group 11
