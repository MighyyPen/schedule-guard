# Provenance of the stage 9 result files

The CSV files in this folder (error_*, explanation_*, recency_check, drift_by_half_year,
stability_*, supplementary_access_log) were produced on the original database by a group member
on 29/11/2026 (working-copy commit 8fa6001, see `supplementary_access_log.csv`) and committed here
as supplied. Their test-period metrics match the stored final results (XGBoost AUC-PR 0.226 at 0 days).

The stage 9 scripts in this repository are the versions written for protocol §9 to §12. The
supplied files differ from what these scripts would write, so they cannot all be regenerated here
as they stand:

- `explanation_monotonicity.csv` has no script in this repository (exploratory, protocol §13.2).
- `stability_summary.csv` was run on 500 issues of one development fold; the default here is 2,000.
- `recency_check.csv` and `explanation_consistency.csv` use different column layouts.
- `explanation_consistency.csv` has no "same top factor" column.

The files from the earlier second-machine rebuild (28/11/2026) are not used anywhere.

Maintained by Group 11
