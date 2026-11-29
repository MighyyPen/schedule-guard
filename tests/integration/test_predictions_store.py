"""Integration: stored predictions and model metadata pass their validators; re-runs replace."""

import pandas as pd
import pytest

import schedule_guard.models.train as tr
from schedule_guard.db.schemas import ensure_collections
from schedule_guard.models.search import sample_configs
from schedule_guard.models.store import store
from tests.leakage.test_training_ignores_test import CUTOFF, synthetic_table


@pytest.fixture
def small_search(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tr, "sample_configs", lambda m: sample_configs(m, n=2))


@pytest.mark.usefixtures("small_search")
def test_store_writes_valid_records_and_replaces_on_rerun(test_db, tmp_path) -> None:
    ensure_collections(test_db)
    table = synthetic_table(600)
    models = tr.train_all(table, ("xgboost", "prevalence"), (0,), CUTOFF, n_jobs=1)
    counts = store(test_db, models, table, CUTOFF, tmp_path)
    assert test_db.predictions.count_documents({}) == sum(counts.values()) > 0
    assert test_db.models.count_documents({"current": True}) == 2
    assert (tmp_path / f"{models[0].model_version}.json").exists()

    store(test_db, models, table, CUTOFF, tmp_path)  # same versions: replaced, not duplicated
    assert test_db.predictions.count_documents({}) == sum(counts.values())
    assert test_db.models.count_documents({}) == 2

    doc = test_db.predictions.find_one({"split": "test"})
    assert doc["model_version"] == models[0].model_version or doc["model_type"] == "prevalence"
    n_test = int((table["snapshot_time"] >= pd.Timestamp(CUTOFF)).sum())
    assert test_db.predictions.count_documents({"split": "test"}) == 2 * n_test
