# 0005 — Prediction snapshot, field contract, models per tolerance, calibrated display

- **Status:** Accepted — approved by Marvel on 2026-10-22
- **Evidence:** `docs/label_spec.md` §6 (timing data); `docs/data_model.md` (contract)

## Context

The late label is per issue (ADR 0003, `late-v1`). Before features (stage 4) and stored outputs
(stages 5–7) can be built, four things must be fixed:

1. when a prediction is made;
2. the fields the pipeline writes and the app reads;
3. how many models are trained;
4. how calibrated probabilities relate to SHAP explanations.

## Decision

1. **Snapshot = commitment (option A).** One prediction per labelled issue, at
   `snapshot_time = labels.deadline_set_at`, the moment its first fix version was assigned.
   Every feature uses only information available at or before that instant.
2. **Field contract approved as drafted** (`docs/data_model.md`, "Prediction and explanation
   contract"): `predictions`, `explanations` and `feature_importance`, keyed by
   `issue_id` + `model_version` + `tolerance_days`. Only XGBoost predictions get TreeSHAP
   explanations; baselines get predictions only. Changes from now on need an ADR.
3. **One model per tolerance** (0, 1 and 7 days) for each model type.
4. **Calibrated risk, raw-score explanation.** The app shows the calibrated probability as the
   risk and explains the model's raw log-odds score. It states that contributions are on the
   model's internal scale and that higher means more likely late. The additivity test applies
   on the raw scale. Calibration is monotonic, so the risk ranking is the same on both scales.

## Consequences

- **Rows:** 29,826 per tolerance, with no repeated issues, so time-ordered splits need no
  grouping.
- **Thin issue history:** 38–71% of snapshots fall at creation, so features draw mainly on
  issue attributes at creation and project context up to the snapshot (workload, recent
  lateness, version progress). The issue's own history is often empty at that point. This is
  reported as a limitation, not tuned around.
- **Mock data:** mock data and the app can now be built against the contract (CLAUDE.md §7).
- **Optional sensitivity analysis:** weekly snapshots (option C) remain an optional stage 8
  sensitivity analysis. If added, `snapshot_time` joins the key by ADR.

Maintained by Group 11
