# Stage 9 — supplementary analyses (protocol §9 and §10)

| Script | Reads | Make target |
|---|---|---|
| `run_explanation_quality.py` | stored explanations | `make explanation-quality` |
| `run_error_analysis.py` | stored test predictions + explanations | `make error-analysis` |
| `run_recency_check.py` | development rows of `features.parquet` only | `make recency` |
| `run_stability.py` | development rows of `features.parquet` + committed `tuning_results.csv` | `make stability` |
| `run_plausibility.py` | committed `feature_importance.csv` + `docs/literature/feature_evidence.csv` | `make plausibility` |
| `make_report_tables.py` | committed CSVs only (no database) | `make report-tables` |

None of them refits for the test period or re-scores it. Do **not** run
`reports/stage8_final/run_final_evaluation.py`. Order: commit protocol §10, then run the three
analysis scripts, then `make report-tables`, then commit the CSVs and `supplementary_access_log.csv`.

Maintained by Group 11
