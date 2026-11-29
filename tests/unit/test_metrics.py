"""Unit tests for schedule_guard.evaluate.metrics."""

import numpy as np
import pytest
from sklearn.metrics import (
    average_precision_score,
    f1_score,
    matthews_corrcoef,
    precision_score,
    recall_score,
    roc_auc_score,
)

from schedule_guard.config import RANDOM_SEED
from schedule_guard.evaluate import metrics as m


@pytest.fixture(scope="module")
def sample():
    rng = np.random.default_rng(RANDOM_SEED)
    y = (rng.random(3_000) < 0.17).astype(int)
    p = np.clip(0.17 + 0.25 * (y - 0.17) + rng.normal(0, 0.12, 3_000), 0.001, 0.999)
    return y, p, p >= 0.2


def test_point_metrics_match_scikit_learn(sample) -> None:
    y, p, pred = sample
    got = m.point(y, p, pred)
    assert got["auc_pr"] == pytest.approx(average_precision_score(y, p))
    assert got["roc_auc"] == pytest.approx(roc_auc_score(y, p))
    assert got["precision"] == pytest.approx(precision_score(y, pred))
    assert got["recall"] == pytest.approx(recall_score(y, pred))
    assert got["f1"] == pytest.approx(f1_score(y, pred))
    assert got["mcc"] == pytest.approx(matthews_corrcoef(y, pred))
    assert got["brier"] == pytest.approx(np.mean((p - y) ** 2))


def test_degenerate_cases() -> None:
    y = np.array([0, 1, 0, 0])
    assert m.mcc(y, np.zeros(4, bool)) == 0.0  # undefined -> 0
    assert m.precision(y, np.zeros(4, bool)) == 0.0
    assert m.roc_auc(y, np.full(4, 0.3)) == 0.5
    assert m.auc_pr(y, np.full(4, 0.3)) == pytest.approx(0.25)  # = prevalence


def test_ece_is_zero_when_perfectly_calibrated() -> None:
    rng = np.random.default_rng(RANDOM_SEED)
    p = rng.random(200_000)
    y = (rng.random(200_000) < p).astype(int)
    assert m.ece(y, p) < 0.01
    assert m.ece(y, np.clip(p + 0.2, 0, 1)) > 0.15


def test_reliability_rows() -> None:
    rows = m.reliability(np.array([0, 1, 1, 0]), np.array([0.05, 0.95, 0.91, 0.12]))
    assert [r["bin"] for r in rows] == [0, 1, 9]
    assert sum(r["n"] for r in rows) == 4


def test_bootstrap_is_deterministic_and_brackets_the_estimate(sample) -> None:
    y, p, pred = sample
    idx = m.bootstrap_indices(len(y), b=300)
    assert np.array_equal(idx, m.bootstrap_indices(len(y), b=300))
    res = m.with_ci(y, p, pred, idx)
    for k in m.METRICS:
        r = res[k]
        assert r["ci_low"] <= r["estimate"] <= r["ci_high"], k
        assert r["ci_low"] < r["ci_high"], k


def test_paired_difference_of_a_model_with_itself_is_zero(sample) -> None:
    y, p, _ = sample
    idx = m.bootstrap_indices(len(y), b=200)
    d = m.paired_difference(y, p, p, idx)
    assert d["estimate"] == 0 and d["ci_low"] == 0 and d["ci_high"] == 0
    assert not d["a_better"] and not d["b_better"]


def test_paired_difference_detects_a_clearly_better_model(sample) -> None:
    y, p, _ = sample
    noise = np.random.default_rng(1).random(len(y))
    idx = m.bootstrap_indices(len(y), b=300)
    d = m.paired_difference(y, p, noise, idx)
    assert d["a_better"] and d["ci_low"] > 0


def test_summarise_flattens() -> None:
    row = m.summarise({"auc_pr": {"estimate": 0.3, "ci_low": 0.2, "ci_high": 0.4}})
    assert row == {"auc_pr": 0.3, "auc_pr_ci_low": 0.2, "auc_pr_ci_high": 0.4}
