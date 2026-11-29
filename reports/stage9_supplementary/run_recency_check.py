"""Late-rate drift and the recency check for one project (protocol §10.2).

Development rows only: the features table is cut at the test cutoff before anything else, and
``recency_check`` refuses a frame that contains test rows. No test-period issue is scored.
Writes ``drift_by_half_year.csv`` and ``recency_check.csv`` next to this script.

Usage: ``python reports/stage9_supplementary/run_recency_check.py --project JRASERVER``.
"""

from __future__ import annotations

import argparse

import pandas as pd
from _common import OUT, log_access

from schedule_guard.config import LATE_TOLERANCE_DAYS, get_settings
from schedule_guard.evaluate import supplementary as sup
from schedule_guard.models.splits import TEST_CUTOFF, development


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", default="JRASERVER")
    ap.add_argument("--windows", type=int, nargs="+", default=[365, 730])
    args = ap.parse_args()
    table = pd.read_parquet(get_settings().data_dir / "interim" / "features.parquet")
    dev = development(table[table["snapshot_time"] < pd.Timestamp(TEST_CUTOFF)], TEST_CUTOFF)
    assert (dev["snapshot_time"] < pd.Timestamp(TEST_CUTOFF)).all()
    log_access("run_recency_check.py", "features.parquet (development rows only)", args.project)
    sup.drift_table(dev, tolerance=0).to_csv(OUT / "drift_by_half_year.csv", index=False)
    parts = [sup.recency_check(dev, args.project, t, args.windows) for t in LATE_TOLERANCE_DAYS]
    res = pd.concat(parts, ignore_index=True)
    res.to_csv(OUT / "recency_check.csv", index=False)
    print(res.to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
