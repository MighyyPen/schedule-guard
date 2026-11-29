"""Integration: the final evaluation runs end to end on synthetic data (no real test access)."""

import numpy as np
import pandas as pd
import pytest

import schedule_guard.models.train as tr
from schedule_guard.db.schemas import ensure_collections
from schedule_guard.evaluate import final
from schedule_guard.models.search import sample_configs
from schedule_guard.models.splits import TEST_CUTOFF
from schedule_guard.models.store import store
from tests.leakage.test_training_ignores_test import synthetic_table


@pytest.fixture
def small_search(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tr, "sample_configs", lambda m: sample_configs(m, n=2))


@pytest.mark.usefixtures("small_search")
def test_final_evaluation_end_to_end(test_db, tmp_path) -> None:
    ensure_collections(test_db)
    cutoff = pd.Timestamp(TEST_CUTOFF)
    table = synthetic_table(900)
    cache = tmp_path / "tuning"
    models = tr.train_all(table, final.MODEL_ORDER, (0, 1, 7), cutoff, cache_dir=cache, n_jobs=1)
    store(test_db, models, table, cutoff, tmp_path / "models")

    preds = final.load_test_predictions(test_db)
    n_test = int((table["snapshot_time"] >= cutoff).sum())
    assert len(preds) == 12 * n_test

    metrics, comps = final.main_results(preds)
    scopes = 1 + table.loc[table["snapshot_time"] >= cutoff, "project"].nunique()
    assert len(metrics) == 3 * scopes * 4 and len(comps) == 3 * scopes * 3
    for col in ("auc_pr", "mcc", "brier"):
        assert (metrics[f"{col}_ci_low"] <= metrics[col]).all()
        assert (metrics[col] <= metrics[f"{col}_ci_high"]).all()
    # ECE is biased upward under resampling (noise widens each bin's gap), so its percentile
    # interval can lie above the point estimate. That is disclosed in the results, not a bug.
    assert (metrics["ece_ci_low"] <= metrics["ece_ci_high"]).all()
    prev = metrics[metrics["model_type"] == "prevalence"]
    assert np.allclose(prev["roc_auc"], 0.5)  # constant score

    assert not final.reliability_rows(preds).empty
    assert not final.pr_curve_rows(preds).empty
    sens = final.project_sensitivity(test_db, table, preds)
    assert set(sens["analysis"]) == {"per_project", "leave_one_project_out"}
    cal = final.calibration_sensitivity(test_db, table, preds, cache)
    assert set(cal["calibration"]) == {"platt", "isotonic"} and len(cal) == 6


@pytest.mark.usefixtures("small_search")
def test_calibration_sensitivity_refuses_to_retune(test_db, tmp_path) -> None:
    ensure_collections(test_db)
    cutoff = pd.Timestamp(TEST_CUTOFF)
    table = synthetic_table(600)
    models = tr.train_all(table, ("xgboost",), (0, 1, 7), cutoff, n_jobs=1)
    store(test_db, models, table, cutoff, tmp_path / "models")
    preds = final.load_test_predictions(test_db)
    with pytest.raises(FileNotFoundError, match="refusing to re-tune"):
        final.calibration_sensitivity(test_db, table, preds, tmp_path / "empty-cache")
