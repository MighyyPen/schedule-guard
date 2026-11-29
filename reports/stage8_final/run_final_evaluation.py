"""Stage 8: the final evaluation on the test period (evaluation protocol §6–§7a).

Run once. Every run appends its time, git commit and purpose to ``test_access_log.csv`` (§7a),
and re-runs are disclosed. Writes, next to this script:

- ``test_metrics.csv``: every metric with its 95% bootstrap CI, per tolerance, model and scope
  (all projects, and each project);
- ``comparisons.csv``: paired AUC-PR differences, XGBoost minus each baseline;
- ``reliability.csv``, ``pr_curves.csv``: data for the figures;
- ``sensitivity_projects.csv``: per-project and leave-one-project-out models;
- ``sensitivity_calibration.csv``: isotonic vs Platt calibration;
- ``figures/*.html``: Altair charts (data in the CSVs above).

Usage: ``python reports/stage8_final/run_final_evaluation.py --purpose "final evaluation"``.
"""

from __future__ import annotations

import argparse
import csv
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import altair as alt
import pandas as pd

from schedule_guard.config import get_settings
from schedule_guard.db.client import get_client, get_database
from schedule_guard.evaluate import final
from schedule_guard.models.store import git_commit

OUT = Path(__file__).resolve().parent
FIG = OUT / "figures"
LABELS = {
    "xgboost": "XGBoost",
    "logistic_regression": "Logistic regression",
    "random_forest": "Random forest",
    "prevalence": "Prevalence baseline",
}


def log_access(purpose: str) -> None:
    path = OUT / "test_access_log.csv"
    new = not path.exists()
    with path.open("a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["utc_time", "git_commit", "purpose"])
        w.writerow([datetime.now(UTC).isoformat(timespec="seconds"), git_commit(), purpose])


def figures(
    metrics: pd.DataFrame,
    comps: pd.DataFrame,
    rel: pd.DataFrame,
    pr: pd.DataFrame,
    importance: pd.DataFrame,
) -> None:
    FIG.mkdir(exist_ok=True)
    pr = pr.assign(model=pr["model_type"].map(LABELS))
    alt.Chart(pr).mark_line().encode(
        x=alt.X("recall:Q", title="Recall"),
        y=alt.Y("precision:Q", title="Precision"),
        color=alt.Color("model:N", title="Model"),
        strokeDash="model:N",
        facet=alt.Facet("tolerance_days:O", title="Tolerance (days)", columns=3),
    ).properties(width=260, height=220, title="Precision-recall curves, test period").save(
        FIG / "pr_curves.html"
    )
    rel = rel[rel["model_type"] != "prevalence"].assign(model=rel["model_type"].map(LABELS))
    # The diagonal is a series in the same data, because Altair cannot facet layers that use
    # different data.
    perfect = pd.DataFrame(
        [
            {
                "tolerance_days": t,
                "model": "Perfect calibration",
                "mean_predicted": x,
                "observed_rate": x,
                "n": None,
            }
            for t in rel["tolerance_days"].unique()
            for x in (0.0, 0.6)
        ]
    )
    alt.Chart(pd.concat([rel, perfect], ignore_index=True)).mark_line(point=True).encode(
        x=alt.X("mean_predicted:Q", title="Mean predicted risk"),
        y=alt.Y("observed_rate:Q", title="Observed late rate"),
        color=alt.Color("model:N", title="Model"),
        strokeDash="model:N",
        tooltip=["model", "n", "mean_predicted", "observed_rate"],
        facet=alt.Facet("tolerance_days:O", title="Tolerance (days)", columns=3),
    ).properties(
        width=260, height=220, title="Reliability (10 equal-width bins), test period"
    ).save(FIG / "reliability.html")
    c = comps[comps["scope"] == "all"].copy()
    base = alt.Chart(c).encode(
        y=alt.Y("comparison:N", title=None),
        color=alt.Color("tolerance_days:O", title="Tolerance (days)"),
    )
    alt.layer(
        base.mark_rule().encode(
            x=alt.X("ci_low:Q", title="AUC-PR difference (95% CI)"), x2="ci_high:Q"
        ),
        base.mark_point(filled=True).encode(x="auc_pr_difference:Q"),
        alt.Chart(pd.DataFrame({"x": [0]})).mark_rule(color="grey").encode(x="x:Q"),
    ).properties(width=520, height=160, title="XGBoost minus each baseline, test period").save(
        FIG / "comparisons.html"
    )
    alt.Chart(importance[importance["rank"] <= 15]).mark_bar().encode(
        x=alt.X("mean_abs_shap:Q", title="Mean |SHAP| (log-odds)"),
        y=alt.Y("feature:N", sort="-x", title=None),
        facet=alt.Facet("tolerance_days:O", title="Tolerance (days)", columns=3),
    ).properties(width=200, height=300, title="Global importance (top 15), test period").save(
        FIG / "importance.html"
    )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--purpose", required=True, help="why the test period is being scored")
    args = ap.parse_args()
    t0 = time.time()
    log_access(args.purpose)
    settings = get_settings()
    db = get_database(get_client(settings), settings)
    table = pd.read_parquet(settings.data_dir / "interim" / "features.parquet")
    preds = final.load_test_predictions(db)
    metrics, comps = final.main_results(preds)
    metrics.to_csv(OUT / "test_metrics.csv", index=False)
    comps.to_csv(OUT / "comparisons.csv", index=False)
    rel = final.reliability_rows(preds)
    rel.to_csv(OUT / "reliability.csv", index=False)
    pr = final.pr_curve_rows(preds)
    pr.to_csv(OUT / "pr_curves.csv", index=False)
    final.project_sensitivity(db, table, preds).to_csv(
        OUT / "sensitivity_projects.csv", index=False
    )
    final.calibration_sensitivity(
        db, table, preds, settings.data_dir / "interim" / "tuning"
    ).to_csv(OUT / "sensitivity_calibration.csv", index=False)
    importance = pd.read_csv(OUT.parent / "stage6_explanations" / "feature_importance.csv")
    figures(metrics, comps, rel, pr, importance)
    print(f"done in {time.time() - t0:.0f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
