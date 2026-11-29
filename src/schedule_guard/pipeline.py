"""Single pipeline entry point: import → clean → label → features → train → explain → store.

Implemented so far: ``import`` (selected projects' raw issues into MongoDB), ``clean``
(normalised collections + exclusion report), ``label`` (the late label, ADR 0003) and
``features`` (the modelling table, ``docs/feature_catalogue.md``) and ``train`` (tuned,
calibrated models and stored predictions, ``docs/evaluation_protocol.md``) and ``explain``
(TreeSHAP explanations for every test prediction of the current XGBoost models).

Usage: ``python -m schedule_guard.pipeline [--stages import,clean,label,features,train,explain]``
(``make reproduce``).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from schedule_guard.clean.cleaner import clean
from schedule_guard.clean.report import exclusion_rows, quality_rows, write_csv
from schedule_guard.config import LATE_TOLERANCE_DAYS, SELECTED_PROJECTS, get_settings
from schedule_guard.db.client import get_client, get_database, ping
from schedule_guard.db.schemas import ensure_collections
from schedule_guard.features.table import build_table, feature_summary, save_table
from schedule_guard.ingest.dataset import ZIP_NAME, load_field_information, raw_dir
from schedule_guard.ingest.feasibility import load_field_ids
from schedule_guard.ingest.importer import import_raw
from schedule_guard.labels.labeller import label_projects

STAGES = ("import", "clean", "label", "features", "train", "explain")
REPORT_DIR = Path("reports/stage2_clean")
LABEL_REPORT_DIR = Path("reports/stage3_labels")
FEATURE_REPORT_DIR = Path("reports/stage4_features")
MODEL_REPORT_DIR = Path("reports/stage5_models")
EXPLAIN_REPORT_DIR = Path("reports/stage6_explanations")


def main(argv: list[str] | None = None) -> int:
    """Run the requested stages in order and record the run in ``pipeline_runs``."""
    ap = argparse.ArgumentParser(description="Schedule Guard pipeline")
    ap.add_argument("--stages", default=",".join(STAGES), help=f"comma list of {STAGES}")
    args = ap.parse_args(argv)
    stages = [s.strip() for s in args.stages.split(",") if s.strip()]
    unknown = set(stages) - set(STAGES)
    if unknown:
        ap.error(f"unknown stage(s): {sorted(unknown)}")

    settings = get_settings()
    client = get_client(settings)
    if not ping(client):
        print("MongoDB is not reachable: run `make db-start` (and `make db-init` once).")
        return 1
    db = get_database(client, settings)
    ensure_collections(db)

    zip_path = raw_dir(settings.data_dir) / ZIP_NAME
    projects = [p for _, p in SELECTED_PROJECTS]
    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")

    for stage in stages:
        t0 = time.time()
        started = datetime.now(UTC)
        if stage == "import":
            r = import_raw(db, zip_path, SELECTED_PROJECTS, run_id)
            summary = {
                "imported": dict(r.imported),
                "duplicates": dict(r.duplicates),
                "raw_mb": {k: round(v / 1e6, 1) for k, v in r.raw_bytes.items()},
            }
        elif stage == "explain":
            summary = run_explain(db, settings.data_dir)
        elif stage == "train":
            summary = run_train(db, settings.data_dir)
        elif stage == "features":
            table = build_table(db)
            path = save_table(table, settings.data_dir)
            FEATURE_REPORT_DIR.mkdir(parents=True, exist_ok=True)
            feature_summary(table).to_csv(FEATURE_REPORT_DIR / "feature_summary.csv", index=False)
            summary = {"rows": len(table), "columns": table.shape[1], "path": str(path)}
        elif stage == "label":
            r3 = label_projects(db, SELECTED_PROJECTS, run_id)
            rows = exclusion_rows(db, projects, stages=("import", "clean", "label"))
            write_csv(rows, LABEL_REPORT_DIR / "exclusion_report.csv")
            write_csv(label_summary_rows(r3, projects), LABEL_REPORT_DIR / "label_summary.csv")
            summary = {
                "labelled": dict(r3.labelled),
                "excluded": {f"{p}:{r}": n for (p, r), n in r3.excluded.items()},
            }
        else:
            field_ids = load_field_ids(load_field_information(zip_path))
            c = clean(db, SELECTED_PROJECTS, field_ids, run_id)
            write_csv(exclusion_rows(db, projects), REPORT_DIR / "exclusion_report.csv")
            write_csv(quality_rows(db, projects), REPORT_DIR / "data_quality.csv")
            summary = {
                "raw": dict(c.raw),
                "kept": dict(c.kept),
                "excluded": {f"{p}:{r}": n for (p, r), n in c.excluded.items()},
                "changes": dict(c.changes),
                "comments": dict(c.comments),
                "changelog_incomplete": dict(c.changelog_incomplete),
            }
        summary["seconds"] = round(time.time() - t0)
        db.pipeline_runs.insert_one(
            {
                "_id": f"{run_id}:{stage}",
                "stage": stage,
                "started": started,
                "finished": datetime.now(UTC),
                "summary": summary,
            }
        )
        print(f"[{stage}] {json.dumps(summary)}", flush=True)
    return 0


def run_train(db, data_dir: Path) -> dict:
    """Stage ``train``: tune, select, calibrate, refit, store predictions; write the report.

    The report holds validation results only. Test-period metrics are computed once, in the
    final evaluation (protocol §6).
    """
    import pandas as pd

    from schedule_guard.models.factory import MODEL_TYPES
    from schedule_guard.models.splits import TEST_CUTOFF
    from schedule_guard.models.store import store
    from schedule_guard.models.train import train_all

    table = pd.read_parquet(data_dir / "interim" / "features.parquet")
    cutoff = pd.Timestamp(TEST_CUTOFF)
    models = train_all(
        table,
        MODEL_TYPES,
        LATE_TOLERANCE_DAYS,
        cutoff,
        cache_dir=data_dir / "interim" / "tuning",
        progress=lambda m: print(m, flush=True),
    )
    counts = store(db, models, table, cutoff, data_dir / "models")
    MODEL_REPORT_DIR.mkdir(parents=True, exist_ok=True)
    tuning, selected = [], []
    for tm in models:
        for c, params in enumerate(tm.search.configs):
            tuning.append(
                {
                    "model_type": tm.model_type,
                    "tolerance_days": tm.tolerance_days,
                    "config_index": c,
                    "params": json.dumps(params, default=str),
                    **{
                        f"fold{k}_auc_pr": round(float(v), 4)
                        for k, v in enumerate(tm.search.fold_auc_pr[c])
                    },
                    "mean_auc_pr": round(float(tm.search.mean_auc_pr[c]), 4),
                    "selected": c == tm.config_index,
                }
            )
        selected.append(
            {
                "model_type": tm.model_type,
                "tolerance_days": tm.tolerance_days,
                "model_version": tm.model_version,
                "config_index": tm.config_index,
                "cv_auc_pr_mean": round(tm.cv_auc_pr_mean, 4),
                "cv_auc_pr_sd": round(float(pd.Series(tm.cv_auc_pr).std()), 4),
                "platt_a": round(tm.platt.a, 4),
                "platt_b": round(tm.platt.b, 4),
                "threshold": round(tm.threshold, 4),
                "oof_f1": round(tm.oof_f1, 4),
                "n_train_final": tm.n_train_final,
                "params": json.dumps(tm.params, default=str),
            }
        )
    pd.DataFrame(tuning).to_csv(MODEL_REPORT_DIR / "tuning_results.csv", index=False)
    pd.DataFrame(selected).to_csv(MODEL_REPORT_DIR / "selected_models.csv", index=False)
    return {"models": len(models), "predictions": sum(counts.values())}


def run_explain(db, data_dir: Path) -> dict:
    """Stage ``explain``: TreeSHAP for every test prediction of each current XGBoost model."""
    import pandas as pd

    from schedule_guard.explain.explanations import explain_model

    table = pd.read_parquet(data_dir / "interim" / "features.parquet")
    now = datetime.now(UTC)
    rows = [
        explain_model(db, m, table, now)
        for m in db.models.find({"model_type": "xgboost", "current": True}).sort(
            "tolerance_days", 1
        )
    ]
    EXPLAIN_REPORT_DIR.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(EXPLAIN_REPORT_DIR / "explanation_summary.csv", index=False)
    imp = pd.DataFrame(
        list(
            db.feature_importance.find(
                {"model_version": {"$in": [r["model_version"] for r in rows]}}, {"_id": 0}
            )
        )
    )
    imp.sort_values(["tolerance_days", "rank"]).to_csv(
        EXPLAIN_REPORT_DIR / "feature_importance.csv", index=False
    )
    return {
        "explanations": sum(r["explanations"] for r in rows),
        "max_additivity_error": max(r["max_additivity_error"] for r in rows),
    }


def label_summary_rows(r, projects: list[str]) -> list[dict]:
    """Per project: clean issues, labelled issues, label coverage and late counts/rates."""
    rows = []
    for p in projects:
        n, lab = r.issues[p], r.labelled[p]
        row = {
            "project": p,
            "clean_issues": n,
            "labelled": lab,
            "labelled_share": f"{lab / n:.4f}" if n else "",
        }
        for t in LATE_TOLERANCE_DAYS:
            late = r.late[(p, t)]
            row[f"late_{t}d"] = late
            row[f"late_rate_{t}d"] = f"{late / lab:.4f}" if lab else ""
        rows.append(row)
    return rows


if __name__ == "__main__":
    sys.exit(main())
