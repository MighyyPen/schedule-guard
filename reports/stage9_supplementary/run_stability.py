"""Seed stability of the SHAP explanations (protocol §11).

Development rows only: the last validation fold of §2, never the test period. The selected
XGBoost settings come from the committed ``reports/stage5_models/tuning_results.csv`` (no new
tuning, no database), and the features from ``features.parquet``. Each tolerance is retrained
with five seeds and a fixed sample of the fold is explained by every model. Writes
``stability_summary.csv`` and ``stability_models.csv`` next to this script.

Usage: ``python reports/stage9_supplementary/run_stability.py``.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd
from _common import OUT, log_access

from schedule_guard.config import LATE_TOLERANCE_DAYS, get_settings
from schedule_guard.evaluate import supplementary as sup
from schedule_guard.models.splits import TEST_CUTOFF, development

TUNING = Path(__file__).resolve().parents[1] / "stage5_models" / "tuning_results.csv"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", type=int, default=sup.STABILITY_SAMPLE)
    args = ap.parse_args()
    table = pd.read_parquet(get_settings().data_dir / "interim" / "features.parquet")
    dev = development(table[table["snapshot_time"] < pd.Timestamp(TEST_CUTOFF)], TEST_CUTOFF)
    assert (dev["snapshot_time"] < pd.Timestamp(TEST_CUTOFF)).all()
    tuning = pd.read_csv(TUNING)
    log_access(
        "run_stability.py", "features.parquet (development rows only), tuning_results.csv", "§11"
    )
    summaries, models = [], []
    for t in LATE_TOLERANCE_DAYS:
        s, m = sup.stability_check(dev, sup.selected_xgb_params(tuning, t), t, n_sample=args.sample)
        summaries.append(s)
        models.append(m)
        print(f"tolerance {t}d done", flush=True)
    pd.concat(summaries).to_csv(OUT / "stability_summary.csv", index=False)
    pd.concat(models).to_csv(OUT / "stability_models.csv", index=False)
    print(pd.concat(summaries).round(3).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
