# Stage 4 — Snapshot features and interim model

**Result:** 36 features at the commitment snapshot (`docs/feature_catalogue.md`, draft), each
leakage-tested. The evaluation protocol (`docs/evaluation_protocol.md`, draft) was committed
before any training (`fc831e1`). The default-parameter interim models, scored on the 4
validation folds only (the test period was never loaded), show a modest signal: pooled 0-day
AUC-PR 0.25–0.26 against a prevalence of 0.17, with ROC-AUC 0.61–0.64.

## Per project (0-day AUC-PR, mean of folds; `reports/stage4_interim/`)

| Project | Prevalence | Logistic regression | Random forest | XGBoost |
|---|---:|---:|---:|---:|
| JBIDE | 0.193 | 0.291 | 0.326 | 0.315 |
| FLINK | 0.165 | 0.240 | 0.216 | 0.193 |
| JRASERVER | 0.193 | 0.201 | 0.208 | 0.208 |

JBIDE has clear signal, FLINK has some, and JRASERVER has essentially none. The test period is
80% FLINK, so the final pooled result may be weak. That is to be reported, not tuned away
(CLAUDE.md §5.5).

## Tests

- **Leakage:** every registered feature is identical across simulated alternative futures.
  Mutation tests confirm the harness catches three planted leaks: final-state fields, the final
  resolution date and outcomes not yet known.
- **Splits:** time order, the embargo and an untouched test period.
- **Features:** hand-checked feature values.

## Issues found and fixed

- Open/resolved status must come from the resolution changelog: reopened issues would otherwise
  leak the future.
- The 90-day late-rate window was biased towards late issues; it is now keyed on when each
  outcome became known.
- `creator_past_issues` counted the issue itself.

Maintained by Group 11
