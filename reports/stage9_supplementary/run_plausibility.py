"""Plausibility of the global SHAP importance against the literature evidence (protocol §12).

Reads two committed files only: the stored global importance of the current models
(``reports/stage6_explanations/feature_importance.csv``) and the confirmed literature evidence
table (``docs/literature/feature_evidence.csv``). No database, no model, no scoring. Writes
``plausibility_summary.csv`` and ``plausibility_detail.csv`` next to this script.

Usage: ``python reports/stage9_supplementary/run_plausibility.py``.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from _common import OUT, log_access

from schedule_guard.evaluate import supplementary as sup

ROOT = Path(__file__).resolve().parents[2]
IMPORTANCE = ROOT / "reports" / "stage6_explanations" / "feature_importance.csv"
EVIDENCE = ROOT / "docs" / "literature" / "feature_evidence.csv"


def main() -> int:
    importance = pd.read_csv(IMPORTANCE)
    evidence = pd.read_csv(EVIDENCE)
    log_access(
        "run_plausibility.py",
        "feature_importance.csv (stored), docs/literature/feature_evidence.csv",
        "§12",
    )
    summary, detail = sup.plausibility(importance, evidence)
    summary.to_csv(OUT / "plausibility_summary.csv", index=False)
    detail.to_csv(OUT / "plausibility_detail.csv", index=False)
    print(summary.round(3).to_string(index=False))
    print()
    print(detail[detail["rank_in_scope"] <= sup.PLAUSIBILITY_TOP_K].round(3).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
