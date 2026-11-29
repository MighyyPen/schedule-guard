"""Unit tests: search spaces, calibration, threshold rule, raw scores and display ids."""

import numpy as np
import pytest

from schedule_guard.config import RANDOM_SEED
from schedule_guard.models.calibrate import Platt, f1_threshold, fit_platt, raw_score, sigmoid
from schedule_guard.models.display import display_id
from schedule_guard.models.search import N_CONFIGS, TUNED_TYPES, build_model, sample_configs


@pytest.mark.parametrize("model_type", TUNED_TYPES)
def test_configs_are_deterministic_and_in_bounds(model_type: str) -> None:
    a, b = sample_configs(model_type), sample_configs(model_type)
    assert a == b and len(a) == N_CONFIGS
    assert len({tuple(sorted(map(str, c.items()))) for c in a}) > N_CONFIGS // 2
    for c in a:
        if model_type == "xgboost":
            assert 100 <= c["n_estimators"] <= 800 and 2 <= c["max_depth"] <= 8
            assert 0.01 <= c["learning_rate"] <= 0.3
        elif model_type == "logistic_regression":
            assert 1e-3 <= c["C"] <= 1e2
        else:
            assert 1 <= c["min_samples_leaf"] <= 50


@pytest.mark.parametrize("model_type", TUNED_TYPES + ("prevalence",))
def test_build_model_fits(model_type: str) -> None:
    rng = np.random.default_rng(RANDOM_SEED)
    X = rng.normal(size=(200, 4))
    X[::7, 1] = np.nan
    y = (X[:, 0] + rng.normal(size=200) > 1).astype(int)
    params = None if model_type == "prevalence" else sample_configs(model_type)[0]
    m = build_model(model_type, params, y, n_jobs=1).fit(X, y)
    s = raw_score(m, X)
    assert s.shape == (200,) and np.isfinite(s).all()


def test_xgboost_raw_score_is_the_margin() -> None:
    rng = np.random.default_rng(RANDOM_SEED)
    X, y = rng.normal(size=(300, 3)), rng.integers(0, 2, 300)
    m = build_model("xgboost", sample_configs("xgboost")[0], y, n_jobs=1).fit(X, y)
    assert np.allclose(sigmoid(raw_score(m, X)), m.predict_proba(X)[:, 1], atol=1e-6)


def test_platt_recovers_known_parameters() -> None:
    rng = np.random.default_rng(RANDOM_SEED)
    s = rng.normal(size=20_000)
    y = (rng.random(20_000) < sigmoid(1.5 * s - 0.7)).astype(int)
    p = fit_platt(s, y)
    assert p.a == pytest.approx(1.5, abs=0.1) and p.b == pytest.approx(-0.7, abs=0.1)


def test_platt_is_monotonic_and_handles_constant_scores() -> None:
    assert np.all(np.diff(Platt(2.0, 0.1)(np.linspace(-5, 5, 50))) > 0)
    c = fit_platt(np.zeros(10), np.array([1, 0, 0, 0, 0, 1, 0, 0, 0, 0]))
    assert c.a == 0.0 and c(np.zeros(1))[0] == pytest.approx(0.2)


def test_f1_threshold_picks_the_best_cut() -> None:
    prob = np.array([0.9, 0.8, 0.7, 0.3, 0.2, 0.1])
    y = np.array([1, 1, 0, 1, 0, 0])
    t, f1 = f1_threshold(prob, y)
    # >=0.8 -> P=1, R=2/3, F1=0.8; >=0.3 -> P=0.75, R=1, F1=0.857 (best)
    assert t == 0.3 and f1 == pytest.approx(6 / 7)


def test_f1_threshold_constant_scores_predict_all_positive() -> None:
    t, f1 = f1_threshold(np.full(10, 0.2), np.array([1, 1] + [0] * 8))
    assert t == 0.2 and f1 == pytest.approx(2 * 0.2 / 1.2)


def test_display_id_is_stable_and_hides_the_key() -> None:
    a = display_id("RedHat:14378072", "JBIDE")
    assert a == display_id("RedHat:14378072", "JBIDE")
    assert a.startswith("JBIDE-") and len(a) == len("JBIDE-") + 10
    assert "14378072" not in a and a != display_id("RedHat:14378073", "JBIDE")


def test_prevalence_baseline_predicts_the_training_late_rate(monkeypatch) -> None:
    import schedule_guard.models.train as tr
    from tests.leakage.test_training_ignores_test import CUTOFF, synthetic_table

    table = synthetic_table(800)
    (m,) = tr.train_all(table, ("prevalence",), (0,), CUTOFF, n_jobs=1)
    assert (m.platt.a, m.platt.b) == (1.0, 0.0)
    dev = table[table["snapshot_time"] < CUTOFF]
    known = (dev["resolved"] < CUTOFF) & (dev["deadline"] < CUTOFF)
    test = table[table["snapshot_time"] >= CUTOFF]
    p = tr.score(m, test)["probability_late"]
    assert np.allclose(p, dev.loc[known, "late_0d"].mean())


def test_display_ids_are_unique_for_every_labelled_issue_count_scale() -> None:
    """At 10 hex, 100,000 ids in one project do not collide (the perf-test scale; ADR 0007)."""
    ids = {display_id(f"R:{i}", "P") for i in range(100_000)}
    assert len(ids) == 100_000


def test_store_refuses_colliding_display_ids() -> None:
    from schedule_guard.models.store import DisplayIdCollision, check_unique_display_ids

    ok = [{"display_id": "P-1", "issue_id": "a"}, {"display_id": "P-1", "issue_id": "a"}]
    check_unique_display_ids(ok)  # same issue twice (several tolerances) is fine
    with pytest.raises(DisplayIdCollision):
        check_unique_display_ids(
            [{"display_id": "P-1", "issue_id": "a"}, {"display_id": "P-1", "issue_id": "b"}]
        )
