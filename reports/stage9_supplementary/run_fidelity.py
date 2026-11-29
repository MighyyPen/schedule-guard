"""Deletion fidelity of the SHAP explanations (protocol §14).

Development rows only: the last validation fold of §2, never the test period. Uses the selected
XGBoost settings from the committed ``reports/stage5_models/tuning_results.csv`` and the features
from ``features.parquet`` (no database, no new tuning). Writes ``fidelity_summary.csv`` next to
this script and one row to the supplementary access log.

Usage: ``python reports/stage9_supplementary/run_fidelity.py``.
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
    ap.add_argument("--sample", type=int, default=sup.FIDELITY_SAMPLE)
    args = ap.parse_args()
    table = pd.read_parquet(get_settings().data_dir / "interim" / "features.parquet")
    dev = development(table[table["snapshot_time"] < pd.Timestamp(TEST_CUTOFF)], TEST_CUTOFF)
    assert (dev["snapshot_time"] < pd.Timestamp(TEST_CUTOFF)).all()
    tuning = pd.read_csv(TUNING)
    log_access(
        "run_fidelity.py", "features.parquet (development rows only), tuning_results.csv", "§14"
    )
    rows = []
    for t in LATE_TOLERANCE_DAYS:
        rows.append(
            sup.deletion_fidelity(dev, sup.selected_xgb_params(tuning, t), t, n_sample=args.sample)
        )
        print(f"tolerance {t}d done", flush=True)
    out = pd.concat(rows)
    out.to_csv(OUT / "fidelity_summary.csv", index=False)
    print(out.round(3).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
