"""Stage 4 interim model: default parameters, scored on the 4 validation folds only.

Follows ``docs/evaluation_protocol.md`` (committed before this script first ran). The test
period is never loaded: rows on or after ``TEST_CUTOFF`` are dropped on read, and an assertion
checks it. Writes, next to this script:

- ``interim_results.csv``: pooled metrics per tolerance, model and fold;
- ``interim_summary.csv``: their mean and standard deviation over folds;
- ``interim_by_project.csv`` and ``interim_by_project_summary.csv``: AUC-PR per project.

Usage: ``python reports/stage4_interim/run_interim.py`` (after ``make reproduce``).
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score

from schedule_guard.config import LATE_TOLERANCE_DAYS, get_settings
from schedule_guard.features.registry import FEATURE_NAMES
from schedule_guard.models.factory import MODEL_TYPES, default_model
from schedule_guard.models.splits import TEST_CUTOFF, development, validation_folds

OUT = Path(__file__).resolve().parent


def main() -> int:
    table = pd.read_parquet(get_settings().data_dir / "interim" / "features.parquet")
    dev = development(table)  # test rows removed here and never touched again
    assert (dev["snapshot_time"] < pd.Timestamp(TEST_CUTOFF)).all()
    folds = validation_folds(dev)
    X = dev[list(FEATURE_NAMES)].to_numpy(dtype=float)
    rows, by_project = [], []
    for t in LATE_TOLERANCE_DAYS:
        y = dev[f"late_{t}d"].to_numpy(dtype=int)
        for m in MODEL_TYPES:
            for f in folds:
                t0 = time.time()
                model = default_model(m, y[f.train])
                model.fit(X[f.train], y[f.train])
                p = model.predict_proba(X[f.validation])[:, 1]
                yv = y[f.validation]
                rows.append({
                    "tolerance_days": t, "model": m, "fold": f.k,
                    "val_start": f.boundary.date(), "val_end": f.end.date(),
                    "n_train": len(f.train), "n_val": len(f.validation),
                    "val_prevalence": round(yv.mean(), 4),
                    "auc_pr": round(average_precision_score(yv, p), 4),
                    "roc_auc": round(roc_auc_score(yv, p), 4),
                    "brier": round(brier_score_loss(yv, p), 4),
                    "seconds": round(time.time() - t0, 1),
                })  # fmt: skip
                for proj, idx in dev.iloc[f.validation].groupby("project").indices.items():
                    if yv[idx].sum() == 0:
                        continue
                    by_project.append({
                        "tolerance_days": t, "model": m, "fold": f.k, "project": proj,
                        "n_val": len(idx), "prevalence": round(yv[idx].mean(), 4),
                        "auc_pr": round(average_precision_score(yv[idx], p[idx]), 4),
                    })  # fmt: skip
                print(rows[-1], flush=True)
    bp = pd.DataFrame(by_project)
    bp.to_csv(OUT / "interim_by_project.csv", index=False)
    bp.groupby(["tolerance_days", "project", "model"])[["prevalence", "auc_pr"]].mean().round(
        3
    ).reset_index().to_csv(OUT / "interim_by_project_summary.csv", index=False)
    res = pd.DataFrame(rows)
    res.to_csv(OUT / "interim_results.csv", index=False)
    summary = (
        res.groupby(["tolerance_days", "model"])[["auc_pr", "roc_auc", "brier", "val_prevalence"]]
        .agg(["mean", "std"])
        .round(4)
    )
    summary.columns = [f"{a}_{b}" for a, b in summary.columns]
    summary.reset_index().to_csv(OUT / "interim_summary.csv", index=False)
    print(summary.to_string())
    return 0


if __name__ == "__main__":
    np.seterr(all="ignore")
    sys.exit(main())
