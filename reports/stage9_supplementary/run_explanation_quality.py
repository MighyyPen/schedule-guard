"""Explanation-quality measures (protocol §9): completeness, consistency, readability proxy.

Reads the stored explanations of the three current XGBoost models. Retrains nothing. Writes
``explanation_completeness.csv``, ``explanation_consistency.csv`` and
``explanation_readability.csv`` next to this script.

Usage: ``python reports/stage9_supplementary/run_explanation_quality.py --purpose "§9 measures"``.
"""

from __future__ import annotations

import argparse

from _common import OUT, log_access

from schedule_guard.config import get_settings
from schedule_guard.db.client import get_client, get_database
from schedule_guard.evaluate import supplementary as sup


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--purpose", required=True)
    args = ap.parse_args()
    settings = get_settings()
    db = get_database(get_client(settings), settings)
    versions = [
        d["model_version"] for d in db.models.find({"current": True, "model_type": "xgboost"})
    ]
    expl = list(
        db.explanations.find(
            {"model_version": {"$in": versions}},
            {"_id": 0, "issue_id": 1, "tolerance_days": 1, "contributions": 1, "statements": 1},
        )
    )
    log_access("run_explanation_quality.py", "explanations", args.purpose)
    for name, df in sup.explanation_quality(expl).items():
        df.to_csv(OUT / f"explanation_{name}.csv", index=False)
        print(name, df.to_string(index=False), sep="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
