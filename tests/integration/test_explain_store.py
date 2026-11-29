"""Integration: stored explanations pass their validators and equal a fresh recomputation."""

import pandas as pd
import pytest

import schedule_guard.models.train as tr
from schedule_guard.db.schemas import ensure_collections
from schedule_guard.explain.explanations import explain_model, recompute
from schedule_guard.models.search import sample_configs
from schedule_guard.models.store import store
from tests.leakage.test_training_ignores_test import CUTOFF, synthetic_table


@pytest.fixture
def small_search(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tr, "sample_configs", lambda m: sample_configs(m, n=2))


@pytest.mark.usefixtures("small_search")
def test_explain_store_and_recompute(test_db, tmp_path) -> None:
    ensure_collections(test_db)
    table = synthetic_table(600)
    models = tr.train_all(table, ("xgboost",), (0,), CUTOFF, n_jobs=1)
    store(test_db, models, table, CUTOFF, tmp_path / "models")
    (tmp_path / "interim").mkdir()
    table.to_parquet(tmp_path / "interim" / "features.parquet")

    model_doc = test_db.models.find_one({"current": True})
    summary = explain_model(test_db, model_doc, table, pd.Timestamp("2026-01-01").to_pydatetime())
    n_test = int((table["snapshot_time"] >= CUTOFF).sum())
    assert summary["explanations"] == n_test == test_db.explanations.count_documents({})
    assert summary["over_1e-5"] == 0
    assert test_db.feature_importance.count_documents({}) == 36

    # every explanation shares its prediction's _id
    pred_ids = set(test_db.predictions.distinct("_id", {"split": "test"}))
    assert set(test_db.explanations.distinct("_id")) == pred_ids

    for stored in test_db.explanations.aggregate([{"$sample": {"size": 10}}]):
        fresh = recompute(test_db, stored["issue_id"], stored["model_version"], tmp_path)
        stored.pop("created_at")
        assert fresh == stored

    explain_model(test_db, model_doc, table, pd.Timestamp("2026-01-02").to_pydatetime())
    assert test_db.explanations.count_documents({}) == n_test  # re-run replaces
