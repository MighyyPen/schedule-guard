"""Supplementary analyses (protocol §9, §10) on synthetic data: no database, no test scoring."""

import numpy as np
import pandas as pd
import pytest

from schedule_guard.evaluate import supplementary as sup
from schedule_guard.features.registry import FEATURE_NAMES
from schedule_guard.models.splits import TEST_CUTOFF, development


def _preds() -> pd.DataFrame:
    # tolerance 0: 2 TP, 1 FP, 1 FN, 2 TN across two projects
    rows = [
        ("a", "P1", 0.9, True, True),
        ("b", "P1", 0.8, True, True),
        ("c", "P1", 0.7, True, False),
        ("d", "P2", 0.1, False, True),
        ("e", "P2", 0.1, False, False),
        ("f", "P2", 0.2, False, False),
    ]
    return pd.DataFrame(
        [
            {
                "issue_id": i,
                "project": p,
                "model_type": "xgboost",
                "tolerance_days": 0,
                "probability_late": pr,
                "predicted_late": pl,
                "actual_late": al,
            }
            for i, p, pr, pl, al in rows
        ]
    )


def _doc(issue, t, shaps, shown):
    order = sorted(enumerate(shaps), key=lambda x: -abs(x[1]))
    contrib = [
        {"feature": f"f{j}", "value": 1.0, "shap": s, "rank": r + 1}
        for r, (j, s) in enumerate(order)
    ]
    statements = [
        {"text": f"Factor {c['feature']} raises risk.", "feature": c["feature"], "shap": c["shap"]}
        for c in contrib[:shown]
    ]
    return {
        "issue_id": issue,
        "tolerance_days": t,
        "contributions": contrib,
        "statements": statements,
    }


def test_error_table_counts():
    t = sup.error_table(_preds())
    a = t[t["scope"] == "all"].iloc[0]
    assert (a.tp, a.fp, a.fn, a.tn) == (2, 1, 1, 2)
    assert a.precision == pytest.approx(2 / 3) and a.recall == pytest.approx(2 / 3)
    assert set(t["scope"]) == {"all", "P1", "P2"}


def test_error_cases_pick_fp_and_fn_with_factors():
    docs = [_doc(i, 0, [0.5, -0.2, 0.1], 2) for i in "abcdef"]
    c = sup.error_cases(_preds(), docs, n=5)
    assert set(c["kind"]) == {"false_positive", "false_negative"}
    assert c[c["kind"] == "false_positive"]["issue_id"].tolist() == ["c"]
    assert c[c["kind"] == "false_negative"]["issue_id"].tolist() == ["d"]
    assert "f0" in c.iloc[0]["top_factors"]


def test_error_factor_summary_shares_sum_to_one():
    docs = [_doc(i, 0, [0.5, -0.2, 0.1], 2) for i in "abcdef"]
    s = sup.error_factor_summary(_preds(), docs)
    assert s.groupby("outcome")["share_of_outcome"].sum().round(9).eq(1).all()


def test_completeness_matches_definition():
    d = _doc("a", 0, [0.6, -0.3, 0.1], 2)
    assert sup.completeness(d) == pytest.approx(0.9 / 1.0)
    assert np.isnan(sup.completeness(_doc("a", 0, [0.0, 0.0], 1)))


def test_consistency_and_readability():
    docs = []
    base = [0.9, 0.8, 0.7, 0.6, 0.5, 0.1, 0.05]
    for t, shaps in ((0, base), (1, base), (7, [0.1, 0.05, 0.5, 0.6, 0.7, 0.8, 0.9])):
        docs.append(_doc("x", t, shaps, 3))
    q = sup.explanation_quality(docs)
    c = q["consistency"].set_index("pair")
    assert c.loc["0 vs 1", "top5_overlap_mean"] == 1.0 and c.loc["0 vs 1", "same_top_factor"] == 1.0
    assert c.loc["0 vs 7", "top5_overlap_mean"] == pytest.approx(3 / 5)
    assert c.loc["0 vs 7", "same_top_factor"] == 0.0
    r = q["readability"]
    assert (r["n_statements"] == 3).all() and (r["words_per_statement"] == 4).all()
    comp = q["completeness"].set_index("tolerance_days")
    assert 0 < comp.loc[0, "mean"] < 1


def _dev(n=1500, seed=3, with_test=False):
    rng = np.random.default_rng(seed)
    snap = pd.Timestamp("2016-01-01") + pd.to_timedelta(np.sort(rng.integers(0, 365 * 3, n)), "D")
    X = rng.normal(size=(n, len(FEATURE_NAMES)))
    late = rng.random(n) < 1 / (1 + np.exp(-(X[:, 0] - 1.0)))
    df = pd.DataFrame(X, columns=list(FEATURE_NAMES))
    df["project"] = rng.choice(["JRASERVER", "FLINK"], n)
    df["snapshot_time"] = snap
    df["resolved"] = snap + pd.Timedelta(days=5)
    df["deadline"] = snap + pd.Timedelta(days=3)
    for t in (0, 1, 7):
        df[f"late_{t}d"] = late
    if with_test:
        df.loc[df.index[-5:], "snapshot_time"] = pd.Timestamp(TEST_CUTOFF) + pd.Timedelta(days=1)
    return df


def test_drift_table_uses_development_only():
    d = sup.drift_table(_dev(with_test=True))
    assert d["n"].sum() == 1500 - 5
    assert d["half_year"].str.match(r"\d{4}-H[12]").all()


def test_recency_check_runs_and_pairs_the_arms():
    dev = development(_dev(), TEST_CUTOFF)
    r = sup.recency_check(dev, "JRASERVER", 0, windows_days=(180,))
    assert len(r) >= 1
    assert (r["n_train_recent"] < r["n_train_full"]).all()
    assert r["auc_pr_full"].between(0, 1).all()


def test_recency_check_refuses_test_rows():
    with pytest.raises(ValueError, match="test period"):
        sup.recency_check(_dev(with_test=True), "JRASERVER")


FIXED = {
    "n_estimators": 15,
    "max_depth": 3,
    "learning_rate": 0.2,
    "subsample": 1.0,
    "colsample_bytree": 1.0,
    "min_child_weight": 1.0,
    "reg_lambda": 1.0,
    "gamma": 0.0,
}


def test_stability_is_perfect_when_the_seed_cannot_matter():
    dev = development(_dev(n=1200), TEST_CUTOFF)
    s, models = sup.stability_check(dev, FIXED, 0, seeds=(1, 2, 3), n_sample=150)
    s = s.set_index("measure")
    assert s.loc["top5_overlap", "mean"] == 1.0
    assert s.loc["same_top_factor", "mean"] == 1.0
    assert s.loc["spearman_abs_shap", "mean"] == pytest.approx(1.0)
    assert len(models) == 3 and (models["n_explained"] <= 150).all()
    assert (models["max_additivity_error"] < 1e-5).all()


def test_stability_drops_with_subsampling_and_stays_in_range():
    dev = development(_dev(n=1200), TEST_CUTOFF)
    params = {**FIXED, "subsample": 0.5, "colsample_bytree": 0.5}
    s, _ = sup.stability_check(dev, params, 0, seeds=(1, 2, 3), n_sample=150)
    s = s.set_index("measure")
    assert 0 < s.loc["top5_overlap", "mean"] < 1.0
    assert -1 <= s.loc["spearman_abs_shap", "mean"] <= 1.0
    assert s.loc["top5_overlap", "p25"] <= s.loc["top5_overlap", "p75"]


def test_stability_refuses_test_rows_and_reads_selected_params():
    with pytest.raises(ValueError, match="test period"):
        sup.stability_check(_dev(with_test=True), FIXED, 0)
    tuning = pd.DataFrame(
        {
            "model_type": ["xgboost", "xgboost"],
            "tolerance_days": [0, 0],
            "params": ['{"max_depth": 2}', '{"max_depth": 9}'],
            "selected": [True, False],
        }
    )
    assert sup.selected_xgb_params(tuning, 0) == {"max_depth": 2}
    with pytest.raises(ValueError):
        sup.selected_xgb_params(tuning, 7)


def _evidence() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "feature": ["a", "b", "c", "d", "proj"],
            "in_scope": [True, True, True, True, False],
            "n_studies": [3, 2, 1, 0, 0],
            "n_time_aware": [2, 0, 1, 0, 0],
        }
    )


def test_evidence_grade_follows_rule_a():
    assert sup.evidence_grade(3, 2) == "strong"
    assert sup.evidence_grade(5, 1) == "moderate"  # many studies, too few time-aware
    assert sup.evidence_grade(2, 2) == "moderate"
    assert sup.evidence_grade(1, 1) == "weak"
    assert sup.evidence_grade(0, 0) == "none"


def test_plausibility_counts_top_features_and_skips_out_of_scope():
    imp = pd.DataFrame(
        {
            "tolerance_days": [0] * 5,
            "feature": ["a", "b", "c", "d", "proj"],
            "mean_abs_shap": [0.1, 0.4, 0.3, 0.2, 0.9],  # proj is largest but out of scope
        }
    )
    summary, detail = sup.plausibility(imp, _evidence(), top_k=2)
    row = summary.iloc[0]
    assert row["features_in_scope"] == 4
    assert detail["feature"].tolist() == ["b", "c", "d", "a"]  # ranked among in-scope only
    # top two in scope are b (moderate) and c (weak)
    assert row["top_strong"] == 0 and row["top_strong_or_moderate"] == 1
    assert row["share_of_importance_on_strong"] == pytest.approx(0.1 / 1.0)
    assert row["all_features_strong"] == 1


def test_plausibility_rejects_missing_features():
    imp = pd.DataFrame({"tolerance_days": [0], "feature": ["a"], "mean_abs_shap": [0.1]})
    with pytest.raises(ValueError, match="matched"):
        sup.plausibility(imp, _evidence())


def test_deletion_fidelity_shape_and_refusal():
    dev = development(_dev(n=1200), TEST_CUTOFF)
    out = sup.deletion_fidelity(dev, FIXED, 0, ks=(1, 3), n_sample=150, n_draws=5)
    assert list(out["k"]) == [1, 3] and (out["n_issues"] <= 150).all()
    assert (out["mean_abs_change_top_k"] >= 0).all()
    assert out["share_issues_top_gt_random"].between(0, 1).all()
    with pytest.raises(ValueError, match="test period"):
        sup.deletion_fidelity(_dev(with_test=True), FIXED, 0)
