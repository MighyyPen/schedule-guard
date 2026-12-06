# 0013. Deletion fidelity of the SHAP explanations

Date: 29/11/2026. Status: accepted.

## Context
The supervisor's note of 28/11/2026 asks for quantitative evaluation of the SHAP explanations in
terms of stability, fidelity, consistency and plausibility. Stability (§11), consistency (§9) and
plausibility (§12, §13) exist. Fidelity was not measured.

## Decision
Add a deletion-fidelity measure (protocol §14), written before it is run: on the last development
validation fold, compare the change in the model margin when the top-k SHAP features are set to
their training median with the change when k random features are. Development rows only, no
test-period scoring, no pass mark, results reported as found.

## Consequences
- Adds `deletion_fidelity`, `run_fidelity.py`, `make fidelity` and one unit test.
- The result is evidence about this deletion definition only (median replacement).
- The access log records the run.

Maintained by Group 11
