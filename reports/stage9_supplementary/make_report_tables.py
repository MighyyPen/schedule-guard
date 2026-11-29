"""Rebuild the dissertation's headline tables from the committed CSVs (no database, no scoring).

Reads ``reports/stage8_final/*.csv`` (and the stage 9 CSVs when present) and writes
``reported_tables.md`` next to this script, one Markdown table per reported table. Run it to
check that every number in the dissertation matches a committed file.

Usage: ``python reports/stage9_supplementary/make_report_tables.py``.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
FINAL = HERE.parent / "stage8_final"


def md(df: pd.DataFrame, floats: int = 3) -> str:
    cols = list(df.columns)
    lines = ["| " + " | ".join(cols) + " |", "|" + "|".join("---" for _ in cols) + "|"]
    for r in df.itertuples(index=False):
        cells = [f"{v:.{floats}f}" if isinstance(v, float) else str(v) for v in r]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def with_ci(df: pd.DataFrame, col: str) -> pd.Series:
    return df.apply(
        lambda r: f"{r[col]:.3f} [{r[col + '_ci_low']:.3f}, {r[col + '_ci_high']:.3f}]", axis=1
    )


def tables() -> dict[str, pd.DataFrame]:
    out: dict[str, pd.DataFrame] = {}
    tm = pd.read_csv(FINAL / "test_metrics.csv")
    main = tm[tm["scope"] == "all"].copy()
    main["AUC-PR [95% CI]"] = with_ci(main, "auc_pr")
    main["ECE [95% CI]"] = with_ci(main, "ece")
    out["Test metrics, all projects"] = main[
        [
            "tolerance_days",
            "model_type",
            "n",
            "prevalence",
            "AUC-PR [95% CI]",
            "ECE [95% CI]",
            "precision",
            "recall",
        ]
    ]
    pp = tm[(tm["scope"] != "all") & (tm["model_type"] == "xgboost")].copy()
    pp["AUC-PR [95% CI]"] = with_ci(pp, "auc_pr")
    out["XGBoost by project"] = pp[
        ["tolerance_days", "scope", "n", "n_late", "prevalence", "AUC-PR [95% CI]"]
    ]
    comps = pd.read_csv(FINAL / "comparisons.csv")
    comps = comps[comps["scope"] == "all"]
    out["Paired AUC-PR differences (XGBoost minus baseline)"] = comps[
        ["tolerance_days", "comparison", "auc_pr_difference", "ci_low", "ci_high"]
    ]
    for name, f in (
        ("Sensitivity: per-project and leave-one-project-out", "sensitivity_projects.csv"),
        ("Sensitivity: isotonic versus Platt", "sensitivity_calibration.csv"),
    ):
        if (FINAL / f).exists():
            out[name] = pd.read_csv(FINAL / f)
    for name, f in (
        ("Error table", "error_table.csv"),
        ("Explanation completeness", "explanation_completeness.csv"),
        ("Explanation consistency", "explanation_consistency.csv"),
        ("Explanation readability", "explanation_readability.csv"),
        ("Recency check (development folds)", "recency_check.csv"),
    ):
        if (HERE / f).exists():
            out[name] = pd.read_csv(HERE / f)
    return out


def main() -> int:
    parts = [f"### {name}\n\n{md(df)}\n" for name, df in tables().items()]
    (HERE / "reported_tables.md").write_text("\n".join(parts), encoding="utf-8")
    print(f"wrote {HERE / 'reported_tables.md'} ({len(parts)} tables)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
