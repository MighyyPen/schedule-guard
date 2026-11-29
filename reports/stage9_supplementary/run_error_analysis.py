"""Error analysis of the stored test predictions (protocol §10.1).

Reads the stored ``predictions`` and ``explanations`` of the current XGBoost models. It does
not refit, re-score or change anything. Every run is appended to
``supplementary_access_log.csv``. Writes next to this script:

- ``error_table.csv``: confusion counts and rates per tolerance and scope;
- ``error_cases.csv``: the most confident false positives and false negatives with top factors;
- ``error_top_factors.csv``: the top SHAP factor among TP, FP, FN and TN.

Usage: ``python reports/stage9_supplementary/run_error_analysis.py --purpose "error analysis"``.
"""

from __future__ import annotations

import argparse

import pandas as pd
from _common import OUT, log_access

from schedule_guard.config import get_settings
from schedule_guard.db.client import get_client, get_database
from schedule_guard.evaluate import final
from schedule_guard.evaluate import supplementary as sup


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--purpose", required=True)
    ap.add_argument("--cases", type=int, default=10, help="cases per kind and tolerance")
    args = ap.parse_args()
    settings = get_settings()
    db = get_database(get_client(settings), settings)

    preds = final.load_test_predictions(db)
    versions = [
        d["model_version"] for d in db.models.find({"current": True, "model_type": "xgboost"})
    ]
    expl = list(
        db.explanations.find(
            {"model_version": {"$in": versions}},
            {"_id": 0, "issue_id": 1, "tolerance_days": 1, "contributions": 1},
        )
    )
    log_access("run_error_analysis.py", "predictions(test), explanations", args.purpose)
    sup.error_table(preds).to_csv(OUT / "error_table.csv", index=False)
    sup.error_cases(preds, expl, n=args.cases).to_csv(OUT / "error_cases.csv", index=False)
    sup.error_factor_summary(preds, expl).to_csv(OUT / "error_top_factors.csv", index=False)
    print(pd.read_csv(OUT / "error_table.csv").to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
