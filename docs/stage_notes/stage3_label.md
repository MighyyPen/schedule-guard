# Stage 3 — Late label

**Result:** 29,826 of the 100,010 clean issues are labelled (JBIDE 15,946; FLINK 8,115;
JRASERVER 5,765). 17.0% are late at 0 days, 16.1% at 1 day and 14.4% at 7 days. The labels are
identical, issue by issue, to stage 1's independent implementation. The definition is in
[`docs/label_spec.md`](../label_spec.md) and the stored fields are in
[`docs/data_model.md`](../data_model.md).

**Approved 2026-10-22 (ADR 0005):** snapshot at commitment (option A), the field contract as
drafted, one model per tolerance, and calibrated risk explained on the raw score.

## What was built

| Component | Purpose |
|---|---|
| `labels/late.py` | Pure label function: rebuilds the first fix-version set from history, applies the six eligibility rules in order, and computes `days_late` and `late_{0,1,7}d`. Labels carry `LABEL_VERSION = "late-v1"`. |
| `labels/labeller.py` | Stage `label`: labels every clean issue per project, rewrites `labels` and the label-stage `exclusions` (re-runs replace). |
| `clean/exclusions.py`, `clean/report.py` | Label reasons join the shared registry. The waterfall now runs archive → import → clean → label and checks the stored count after each stage. |
| `db/schemas.py` | `labels` collection validator and index. |
| `reports/stage3_labels/` | `label_summary.csv`, `exclusion_report.csv` (full waterfall), `cross_check_stage1.py` + `.txt`. |

Run: `make reproduce` (or `python -m schedule_guard.pipeline --stages label`, 4 s).

## How it was tested

- **Unit (25):** every exclusion rule, first-set reconstruction (initial set, later additions,
  moves, removal everywhere, same-second ordering by numeric history id), strict tolerance
  boundaries at exactly 0, 1 and 7 days, the earliest-released version winning, undated
  versions ignored, and a slipped issue labelled against its first version.
- **Leakage (2):** on 2,000 randomly generated issues (seed 42), every label satisfies
  `created ≤ deadline_set_at < resolved` and `deadline_set_at < deadline`, and an assignment
  exactly at resolution is excluded.
- **Integration (1):** labels and exclusions reconcile with clean issues; a re-run doesn't
  duplicate anything.
- **Real data:** the same 29,826 issues are labelled as by stage 1's code re-run on the stored
  raw documents, with a maximum `days_late` difference of 0 and 0 flag disagreements.
- **Totals:** `make test`: 107 passed.

## Limitations

- **Labelled share:** 12–58% of clean issues are labelled, so results describe *planned,
  completed* work. In JRASERVER, 52.8% of issues close without the work being done, mostly
  Suggestions.
- **Final release dates:** release dates are final values at crawl. They are fine for the label
  but excluded from features (ADR 0003).
- **Deadline at creation:** 38–71% of deadlines are set at creation. Under snapshot option A,
  features rely on issue attributes and project context rather than the issue's own history.
- **Stale labels after cleaning:** re-running `clean` alone leaves `labels` from the previous
  run in place. They stay correct only if the clean data is unchanged, so `make reproduce` runs
  every stage in order.

Maintained by Group 11
