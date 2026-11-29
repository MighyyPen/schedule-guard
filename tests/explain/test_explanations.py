"""Explanations: additivity, agreement with XGBoost, template rules and traceability."""

import math
import re

import numpy as np
import pytest
import xgboost as xgb

from schedule_guard.config import RANDOM_SEED
from schedule_guard.explain.explanations import contributions, explanation_docs, importance_docs
from schedule_guard.explain.shap_values import ADDITIVITY_TOLERANCE, tree_shap
from schedule_guard.explain.template import (
    FEATURE_TEXT,
    MAX_STATEMENTS,
    MIN_ABS_SHAP,
    TEMPLATE_VERSION,
    missing_templates,
    statement,
    statements,
    value_text,
)
from schedule_guard.features.registry import FEATURE_NAMES


@pytest.fixture(scope="module")
def fitted():
    """A model whose raw outputs are close to the real models' range (about -2.2 to 1.4).

    32-bit rounding grows with the size of the raw output, so the additivity tolerance (ADR
    0006) is tested at a realistic scale. An extreme model (outputs around +-11) shows gaps up
    to 1.2e-5; see ``test_rounding_grows_with_output_size``.
    """
    rng = np.random.default_rng(RANDOM_SEED)
    n, k = 1_500, len(FEATURE_NAMES)
    X = rng.normal(size=(n, k))
    X[rng.random((n, k)) < 0.1] = np.nan  # missing values, as in the real table
    y = (
        (0.6 * np.nan_to_num(X[:, 0]) - 0.6 * np.nan_to_num(X[:, 3]) + rng.normal(size=n)) > 1
    ).astype(int)
    model = xgb.XGBClassifier(
        n_estimators=150, max_depth=4, learning_rate=0.02, random_state=RANDOM_SEED, n_jobs=1
    ).fit(X, y)
    margin = model.predict(X, output_margin=True)
    # slightly wider than the real range (-2.2 to 1.4), so this is the stricter case
    assert -4.5 < margin.min() and margin.max() < 3.5, "fixture must match the real scale"
    return model, X


# ---- additivity and agreement ---------------------------------------------------------


def test_additivity_within_tolerance(fitted) -> None:
    model, X = fitted
    res = tree_shap(model, X)
    assert res.values.shape == X.shape
    assert res.additivity_error.max() <= ADDITIVITY_TOLERANCE


def test_rounding_grows_with_output_size() -> None:
    """Documents ADR 0006's limit: 32-bit gaps scale with the raw output, so a model with far
    more extreme scores than ours would need the absolute tolerance revisited."""
    rng = np.random.default_rng(RANDOM_SEED)
    X = rng.normal(size=(1_500, len(FEATURE_NAMES))) * 3
    y = ((X[:, 0] - X[:, 3]) > 1).astype(int)
    model = xgb.XGBClassifier(
        n_estimators=300, max_depth=6, learning_rate=0.1, random_state=RANDOM_SEED, n_jobs=1
    ).fit(X, y)
    res = tree_shap(model, X)
    big = np.abs(res.margin) > 5
    assert big.any() and res.additivity_error[big].max() > res.additivity_error[~big].max()


def test_shap_equals_xgboost_native_treeshap(fitted) -> None:
    model, X = fitted
    res = tree_shap(model, X)
    native = model.get_booster().predict(xgb.DMatrix(X, missing=np.nan), pred_contribs=True)
    assert np.allclose(native[:, :-1], res.values, atol=1e-6)
    assert native[0, -1] == pytest.approx(res.base_value, abs=1e-6)


def test_margin_is_the_models_raw_output(fitted) -> None:
    model, X = fitted
    res = tree_shap(model, X)
    p = model.predict_proba(X)[:, 1]
    assert np.allclose(1 / (1 + np.exp(-res.margin)), p, atol=1e-6)


# ---- template --------------------------------------------------------------------------


def test_every_registered_feature_has_a_template_entry() -> None:
    assert missing_templates() == []
    assert set(FEATURE_TEXT) == set(FEATURE_NAMES)


@pytest.mark.parametrize("feature", FEATURE_NAMES)
@pytest.mark.parametrize("shap_value", [0.42, -0.42])
def test_wording_is_correlational_and_direction_matches(feature: str, shap_value: float) -> None:
    text = statement(feature, 3.0, shap_value)
    assert "contributed to" in text
    assert not re.search(r"\bcaus", text, re.IGNORECASE)  # never "cause(d)"/"causal"
    assert ("higher" in text) == (shap_value > 0) and ("lower" in text) == (shap_value < 0)
    assert f"{shap_value:+.2f}" in text and "log-odds" in text
    assert statement(feature, 3.0, shap_value) == text  # deterministic


@pytest.mark.parametrize(
    ("feature", "value", "expected"),
    [
        ("is_bug", 1.0, "yes"),
        ("is_bug", 0.0, "no"),
        ("priority_rank", 5.0, "blocker/highest"),
        ("project_late_rate_90d", 0.25, "25%"),
        ("age_days", 1.0, "1 day"),
        ("age_days", 12.4, "12 days"),
        ("n_comments", 3.0, "3"),
        ("original_estimate_hours", math.nan, "unknown"),
        ("summary_length", None, "unknown"),
    ],
)
def test_value_text(feature: str, value, expected: str) -> None:
    assert value_text(feature, value) == expected


def test_statements_take_the_largest_and_skip_tiny_contributions() -> None:
    contrib = [
        {"feature": f, "value": 1.0, "shap": s, "rank": r}
        for r, (f, s) in enumerate(
            zip(FEATURE_NAMES, [0.9, -0.5, 0.3, 0.2, -0.1, 0.05, 0.004, 0.0], strict=False), 1
        )
    ]
    out = statements(contrib)
    assert len(out) == MAX_STATEMENTS
    assert [s["feature"] for s in out] == list(FEATURE_NAMES[:MAX_STATEMENTS])
    small = [{"feature": "is_bug", "value": 1.0, "shap": MIN_ABS_SHAP / 2, "rank": 1}]
    assert statements(small) == []


# ---- documents and traceability ---------------------------------------------------------


def _docs(fitted, n: int = 200):
    model, X = fitted
    res = tree_shap(model, X[:n])
    preds = [
        {
            "_id": f"S:{i}|v|0",
            "issue_id": f"S:{i}",
            "display_id": f"P-{i:06x}",
            "model_version": "v",
            "tolerance_days": 0,
            "snapshot_time": None,
        }
        for i in range(n)
    ]
    return explanation_docs(preds, X[:n], res, created_at=None), res


def test_every_statement_traces_to_one_stored_shap_value(fitted) -> None:
    docs, _ = _docs(fitted)
    n_statements = 0
    for d in docs:
        by_feature = {c["feature"]: c for c in d["contributions"]}
        for s in d["statements"]:
            c = by_feature[s["feature"]]
            assert s["shap"] == c["shap"]
            assert s["text"] == statement(c["feature"], c["value"], c["shap"])
            n_statements += 1
    assert n_statements > len(docs)  # most explanations state several contributions


def test_documents_are_complete_and_add_up(fitted) -> None:
    docs, res = _docs(fitted)
    for d in docs:
        assert d["template_version"] == TEMPLATE_VERSION
        assert [c["rank"] for c in d["contributions"]] == list(range(1, len(FEATURE_NAMES) + 1))
        assert {c["feature"] for c in d["contributions"]} == set(FEATURE_NAMES)
        abs_shap = [abs(c["shap"]) for c in d["contributions"]]
        assert abs_shap == sorted(abs_shap, reverse=True)
        total = d["base_value"] + sum(c["shap"] for c in d["contributions"])
        assert abs(total - d["model_output"]) == pytest.approx(d["additivity_error"], abs=1e-12)
        assert d["additivity_error"] <= ADDITIVITY_TOLERANCE
        assert all(c["value"] is None or not math.isnan(c["value"]) for c in d["contributions"])


def test_contributions_keep_missing_values_as_none() -> None:
    x = np.full(len(FEATURE_NAMES), np.nan)
    c = contributions(x, np.zeros(len(FEATURE_NAMES)))
    assert all(item["value"] is None for item in c)


def test_importance_is_mean_absolute_shap(fitted) -> None:
    _, res = _docs(fitted)
    imp = importance_docs("v", 0, res)
    assert [d["rank"] for d in imp] == list(range(1, len(FEATURE_NAMES) + 1))
    first = imp[0]
    j = FEATURE_NAMES.index(first["feature"])
    assert first["mean_abs_shap"] == pytest.approx(float(np.abs(res.values[:, j]).mean()))
