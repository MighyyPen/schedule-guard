"""Leakage: nothing about the test period can influence tuning, calibration or thresholds.

The whole stage-5 procedure is run on a synthetic table, then run again after every test-period
label is flipped and every test-period feature is scrambled. Selected configurations, Platt
parameters, thresholds, CV scores and model versions must be identical.
"""

import numpy as np
import pandas as pd
import pytest

import schedule_guard.models.train as tr
from schedule_guard.config import RANDOM_SEED
from schedule_guard.features.registry import FEATURE_NAMES
from schedule_guard.models.search import sample_configs

CUTOFF = pd.Timestamp("2020-01-01")


def synthetic_table(n: int = 1_200, seed: int = RANDOM_SEED) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    snap = pd.Timestamp("2016-01-01") + pd.to_timedelta(np.sort(rng.integers(0, 365 * 5, n)), "D")
    X = rng.normal(size=(n, len(FEATURE_NAMES)))
    logit = 1.2 * X[:, 0] - 0.8 * X[:, 1] - 1.5
    late0 = rng.random(n) < 1 / (1 + np.exp(-logit))
    df = pd.DataFrame(X, columns=list(FEATURE_NAMES))
    df.index = pd.Index([f"S:{i}" for i in range(n)], name="issue_id")
    df["project"] = rng.choice(["JBIDE", "FLINK", "JRASERVER"], n)
    df["snapshot_time"] = snap
    df["resolved"] = snap + pd.to_timedelta(rng.integers(1, 60, n), "D")
    df["deadline"] = snap + pd.to_timedelta(rng.integers(1, 60, n), "D")
    df["days_late"] = np.where(late0, 3.0, -3.0)
    for t in (0, 1, 7):
        df[f"late_{t}d"] = late0
    return df


@pytest.fixture
def small_search(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tr, "sample_configs", lambda m: sample_configs(m, n=3))


def _fingerprint(models: list[tr.TrainedModel]) -> list[tuple]:
    return [(m.model_type, m.tolerance_days, m.config_index, round(m.platt.a, 12),
             round(m.platt.b, 12), m.threshold, tuple(np.round(m.cv_auc_pr, 12)),
             m.model_version, m.n_train_final) for m in models]  # fmt: skip


@pytest.mark.usefixtures("small_search")
def test_test_period_cannot_change_any_choice() -> None:
    table = synthetic_table()
    types = ("xgboost", "logistic_regression", "prevalence")
    base = tr.train_all(table, types, (0,), CUTOFF, n_jobs=1)

    poisoned = table.copy()
    test = poisoned["snapshot_time"] >= CUTOFF
    assert test.sum() > 100
    poisoned.loc[test, "late_0d"] = ~poisoned.loc[test, "late_0d"]
    rng = np.random.default_rng(1)
    cols = list(FEATURE_NAMES)
    poisoned.loc[test, cols] = rng.permutation(poisoned.loc[test, cols].to_numpy())
    again = tr.train_all(poisoned, types, (0,), CUTOFF, n_jobs=1)

    assert _fingerprint(base) == _fingerprint(again)


@pytest.mark.usefixtures("small_search")
def test_select_and_fit_refuses_test_rows() -> None:
    table = synthetic_table().sort_values("snapshot_time")
    with pytest.raises(ValueError, match="test period"):
        tr.select_and_fit(table, "logistic_regression", 0, CUTOFF)


@pytest.mark.usefixtures("small_search")
def test_prediction_records_follow_the_contract() -> None:
    table = synthetic_table()
    (m,) = tr.train_all(table, ("xgboost",), (0,), CUTOFF, n_jobs=1)
    recs = tr.prediction_records(m, table, CUTOFF, created_at=pd.Timestamp("2026-01-01"))
    splits = {r["split"] for r in recs}
    assert splits == {"validation", "test"}
    n_test = int((table["snapshot_time"] >= CUTOFF).sum())
    assert sum(r["split"] == "test" for r in recs) == n_test
    assert len({r["_id"] for r in recs}) == len(recs)  # one prediction per issue/version/tol
    r = recs[0]
    assert set(r) == {"_id", "issue_id", "display_id", "project", "model_version", "model_type",
                      "tolerance_days", "snapshot_time", "split", "probability_late",
                      "threshold", "predicted_late", "actual_late", "created_at"}  # fmt: skip
    assert all(0.0 <= x["probability_late"] <= 1.0 for x in recs)
    assert all(x["predicted_late"] == (x["probability_late"] >= x["threshold"]) for x in recs)
    assert all(x["display_id"].split("-")[0] == x["project"] for x in recs)


@pytest.mark.usefixtures("small_search")
def test_control_poisoning_would_change_results_if_used() -> None:
    """If the poisoned rows *were* training rows, the choices would differ (non-vacuous test)."""
    table = synthetic_table()
    later = pd.Timestamp("2021-12-31")  # the poisoned period now sits inside development
    poisoned = table.copy()
    mask = table["snapshot_time"] >= CUTOFF
    poisoned.loc[mask, "late_0d"] = ~poisoned.loc[mask, "late_0d"]
    a = tr.train_all(table, ("logistic_regression",), (0,), later, n_jobs=1)
    b = tr.train_all(poisoned, ("logistic_regression",), (0,), later, n_jobs=1)
    assert _fingerprint(a) != _fingerprint(b)
