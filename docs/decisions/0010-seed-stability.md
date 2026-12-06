# 0010 — Seed stability of the explanations (stage 9)

- **Status:** Proposed — needs Blessing's and Oluwayemi's approval (the protocol is theirs to change)
- **Changes:** `docs/evaluation_protocol.md` gains §11 (addendum, written before the analysis ran)

## Context

The supervisor's evidence requirement for Victor lists stability, fidelity, consistency and
plausibility of the SHAP explanations. §9 left stability "not computed" because it needs refits
with other seeds. The test period was scored once and must not be scored again (CLAUDE.md §5).

## Decision

- Retrain the **already selected** XGBoost settings (no new tuning) with five seeds on the rows
  known before the last development validation fold, and compare the TreeSHAP explanations of a
  fixed sample of that fold's issues.
- The stored models and the stored test-period explanations are not used and not changed.
- `stability_check` raises an error if it receives test-period rows.
- The measures and reporting rules are fixed in §11 before the run.

## Consequences

- New script `reports/stage9_supplementary/run_stability.py`, target `make stability`, three unit
  tests. It needs only `features.parquet` and the committed `tuning_results.csv`, so it can be run
  on any machine and does not depend on which database was rebuilt.
- It tests sensitivity to the training seed only. Plausibility stays not computed.

Maintained by Group 11
