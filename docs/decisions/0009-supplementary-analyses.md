# 0009 — Supplementary analyses after the final evaluation (stage 9)

- **Status:** Proposed — needs Blessing's and Oluwayemi's approval (the protocol is theirs to change)
- **Changes:** `docs/evaluation_protocol.md` gains §10 (addendum, written before the analyses ran)

## Context

Supervisor feedback on the dissertation asked for an error analysis of the test-period
predictions and a check of whether the JRASERVER late rate drifts, so that the project
differences in §4.8 rest on evidence and not on conjecture. The test period was scored once
(2026-10-24) and must not be re-scored (CLAUDE.md §5).

## Decision

- Add `src/schedule_guard/evaluate/supplementary.py` (pure functions) and
  `reports/stage9_supplementary/` (scripts, access log, outputs).
- The error analysis reads **stored** predictions and explanations only.
- The recency check uses **development folds only**; the function raises if given a frame with
  test-period rows. It never loads a test label into a comparison.
- The protocol addendum (§10) fixes the measures before any run. Results are reported as found.
- No model, feature, threshold, calibration or template changes. The field contract is unchanged.

## Consequences

- Two new Makefile targets (`error-analysis`, `recency`), `explanation-quality` for §9 and
  `report-tables` (rebuilds reported tables from committed CSVs, no database).
- The test-access log (stage 8) is unchanged; stage 9 has its own log because it reads stored
  records and does not score.
- Stability across seeds stays not done (§9).

Maintained by Group 11
