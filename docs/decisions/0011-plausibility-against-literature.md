# 0011 — Plausibility of the explanations against the literature (stage 9)

- **Status:** Proposed — needs Blessing's and Oluwayemi's approval (the protocol is theirs to change)
- **Changes:** `docs/evaluation_protocol.md` gains §12 (addendum, written before the analysis ran)

## Context

The supervisor's evidence requirement lists plausibility of the SHAP explanations. §9 left it
"not computed" because the literature column of the feature catalogue was incomplete. The group's
literature workbook now holds the supporting studies for each feature.

## Decision

- Grade each feature by **Rule A** (strong: 3 or more studies with 2 or more time-ordered;
  moderate: 2 or more; weak: 1; none: 0). A stricter rule that also needs consistent direction and
  study quality was considered and not chosen, because most studies do not report direction.
- Compare the stored global importance (mean |SHAP|, test period) with the grades: top-ten counts,
  importance share on strong and on none features, and a rank correlation.
- The evidence table is confirmed by Qudus and committed before the run.

## Consequences

- New file `docs/literature/feature_evidence.csv`, script `run_plausibility.py`, target
  `make plausibility`, three unit tests. It reads only committed files.
- It shows consistency with earlier studies, not correctness. Absence of literature is not
  evidence against a feature.

Maintained by Group 11
