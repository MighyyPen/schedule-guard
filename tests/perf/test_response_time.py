"""Response time: p95 ≤ 2 s per view at 1,000 / 10,000 / 100,000 issues (CLAUDE.md §8).

For each size the test database is filled with contract-exact synthetic records: predictions,
explanations with 36 contributions and template statements, feature importance and a model
document, all built with the real ``display_id``, template and schema code. The app is then
measured in Chromium. Each view is loaded 30 times; one run is the time from navigation until
its table has rendered. Results go to ``reports/stage7_app/response_times.csv``.

Slow (inserting 100,000 explanations takes minutes): run with ``make test-perf``.
"""

from __future__ import annotations

import csv
import time
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pytest

from schedule_guard.config import RANDOM_SEED
from schedule_guard.db.schemas import ensure_collections
from schedule_guard.explain.template import TEMPLATE_VERSION, statements
from schedule_guard.features.registry import FEATURE_NAMES
from schedule_guard.models.display import display_id

SIZES = (1_000, 10_000, 100_000)
RUNS = 30
TARGET_P95_S = 2.0
OUT = Path(__file__).resolve().parents[2] / "reports" / "stage7_app" / "response_times.csv"
VERSION = "xgb-late-v1-0d-perftest"
PROJECTS = ("JBIDE", "FLINK", "JRASERVER")


def synthetic_docs(n: int, seed: int = RANDOM_SEED):
    """Contract-exact predictions, explanations and importance for ``n`` test issues."""
    rng = np.random.default_rng(seed)
    t0 = datetime(2019, 8, 1)
    now = datetime(2026, 1, 1)
    preds, expls = [], []
    for i in range(n):
        iid, project = f"Perf:{i}", PROJECTS[i % 3]
        did = display_id(iid, project)
        shap = rng.normal(0, 0.1, len(FEATURE_NAMES))
        x = rng.normal(5, 3, len(FEATURE_NAMES))
        base = -1.5
        out = float(base + shap.sum())
        prob = float(1 / (1 + np.exp(-out)))
        key = f"{iid}|{VERSION}|0"
        snap = t0 + timedelta(hours=int(rng.integers(0, 24 * 800)))
        preds.append(
            {
                "_id": key,
                "issue_id": iid,
                "display_id": did,
                "project": project,
                "model_version": VERSION,
                "model_type": "xgboost",
                "tolerance_days": 0,
                "snapshot_time": snap,
                "split": "test",
                "probability_late": prob,
                "threshold": 0.18,
                "predicted_late": prob >= 0.18,
                "actual_late": bool(rng.random() < 0.17),
                "created_at": now,
            }
        )
        order = np.argsort(-np.abs(shap), kind="stable")
        contrib = [
            {"feature": FEATURE_NAMES[j], "value": float(x[j]), "shap": float(shap[j]), "rank": r}
            for r, j in enumerate(order, 1)
        ]
        expls.append(
            {
                "_id": key,
                "issue_id": iid,
                "display_id": did,
                "model_version": VERSION,
                "tolerance_days": 0,
                "snapshot_time": snap,
                "base_value": base,
                "model_output": out,
                "additivity_error": 0.0,
                "contributions": contrib,
                "statements": statements(contrib),
                "template_version": TEMPLATE_VERSION,
                "created_at": now,
            }
        )
    imp = [
        {
            "_id": f"{VERSION}|0|{f}",
            "model_version": VERSION,
            "tolerance_days": 0,
            "feature": f,
            "mean_abs_shap": 0.1 / r,
            "rank": r,
            "n_predictions": n,
        }
        for r, f in enumerate(FEATURE_NAMES, 1)
    ]
    return preds, expls, imp


def fill(db, n: int) -> list[str]:
    """Replace the database contents with ``n`` synthetic issues; return their display ids."""
    for c in db.list_collection_names():
        db.drop_collection(c)
    ensure_collections(db)
    preds, expls, imp = synthetic_docs(n)
    db.models.insert_one(
        {
            "_id": VERSION,
            "model_version": VERSION,
            "model_type": "xgboost",
            "tolerance_days": 0,
            "current": True,
            "params": {},
            "config_index": 0,
            "cv_auc_pr": [0.3],
            "cv_auc_pr_mean": 0.3,
            "platt_a": 1.0,
            "platt_b": 0.0,
            "threshold": 0.18,
            "oof_f1": 0.3,
            "n_train_final": n,
            "features": list(FEATURE_NAMES),
            "label_version": "late-v1",
            "test_cutoff": datetime(2019, 7, 12),
            "artifact_path": "none",
            "git_commit": "perf",
            "created_at": datetime(2026, 1, 1),
        }
    )
    for i in range(0, n, 5_000):
        db.predictions.insert_many(preds[i : i + 5_000], ordered=False)
        db.explanations.insert_many(expls[i : i + 5_000], ordered=False)
    db.feature_importance.insert_many(imp)
    return [p["display_id"] for p in preds]


def p95(xs: list[float]) -> float:
    return float(np.percentile(xs, 95))


@pytest.mark.perf
@pytest.mark.parametrize("n", SIZES)
def test_p95_response_time(n, app_db, app_url, page) -> None:
    _, _, db = app_db
    ids = fill(db, n)
    rng = np.random.default_rng(RANDOM_SEED)
    views = {
        "risk_list": lambda: (f"{app_url}/?tolerance=0", "#risk-table tbody tr"),
        "issue": lambda: (
            f"{app_url}/issue?tolerance=0&issue={ids[int(rng.integers(len(ids)))]}",
            "#contributions-table tbody tr",
        ),
        "importance": lambda: (f"{app_url}/importance?tolerance=0", "#importance-table tbody tr"),
    }
    page.goto(views["risk_list"]()[0])  # warm-up: first load starts the Streamlit session
    page.wait_for_selector("#risk-table tbody tr", timeout=60_000)
    rows, fails = [], []
    for view, make in views.items():
        times = []
        for _ in range(RUNS):
            url, ready = make()
            start = time.perf_counter()
            page.goto(url)
            page.wait_for_selector(ready, timeout=60_000)
            times.append(time.perf_counter() - start)
        row = {
            "issues": n,
            "view": view,
            "runs": RUNS,
            "p50_s": round(float(np.median(times)), 3),
            "p95_s": round(p95(times), 3),
            "max_s": round(max(times), 3),
            "target_p95_s": TARGET_P95_S,
            "meets_target": p95(times) <= TARGET_P95_S,
        }
        rows.append(row)
        if not row["meets_target"]:
            fails.append(row)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    new = not OUT.exists()
    with OUT.open("a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        if new:
            w.writeheader()
        w.writerows(rows)
    assert fails == [], f"p95 above {TARGET_P95_S}s: {fails}"
