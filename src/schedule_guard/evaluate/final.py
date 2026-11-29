"""The final evaluation (evaluation protocol §4–§7a): test-period results from stored predictions.

Main results come only from the stored ``predictions`` (test split, current models), so every
number traces to stored records. The sensitivity analyses (§7a) refit the selected pooled
XGBoost configuration without re-tuning, and score test rows with its raw score. AUC-PR does not
change under monotonic calibration, so the raw score gives the same ranking.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from pymongo.database import Database
from sklearn.isotonic import IsotonicRegression
from sklearn.metrics import precision_recall_curve

from schedule_guard.config import LATE_TOLERANCE_DAYS
from schedule_guard.evaluate import metrics as m
from schedule_guard.features.registry import FEATURE_NAMES
from schedule_guard.models.calibrate import raw_score
from schedule_guard.models.search import build_model
from schedule_guard.models.splits import TEST_CUTOFF, development, known_before
from schedule_guard.models.train import load_or_search, search_cache_key

BASELINES = ("logistic_regression", "random_forest", "prevalence")
MODEL_ORDER = ("xgboost", *BASELINES)
CUTOFF = pd.Timestamp(TEST_CUTOFF)


def load_test_predictions(db: Database) -> pd.DataFrame:
    """Stored test predictions of every current model, one row per (model, issue)."""
    current = {d["model_version"]: d for d in db.models.find({"current": True})}
    rows = db.predictions.find(
        {"model_version": {"$in": list(current)}, "split": "test"},
        {
            "_id": 0,
            "issue_id": 1,
            "project": 1,
            "model_version": 1,
            "model_type": 1,
            "tolerance_days": 1,
            "probability_late": 1,
            "predicted_late": 1,
            "actual_late": 1,
            "threshold": 1,
        },
    )
    return pd.DataFrame(list(rows))


def _arrays(df: pd.DataFrame):
    return (
        df["actual_late"].to_numpy(int),
        df["probability_late"].to_numpy(float),
        df["predicted_late"].to_numpy(bool),
    )


def main_results(preds: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Metrics with CIs per (tolerance, model, scope) and paired comparisons with XGBoost."""
    metric_rows, comp_rows = [], []
    for t in LATE_TOLERANCE_DAYS:
        pt = preds[preds["tolerance_days"] == t]
        scopes = [("all", None)] + [(p, p) for p in sorted(pt["project"].unique())]
        for scope, project in scopes:
            ps = pt if project is None else pt[pt["project"] == project]
            by_model = {mt: g.sort_values("issue_id") for mt, g in ps.groupby("model_type")}
            ids = by_model["xgboost"]["issue_id"].to_numpy()
            idx = m.bootstrap_indices(len(ids))
            for mt in MODEL_ORDER:
                g = by_model[mt]
                assert (g["issue_id"].to_numpy() == ids).all(), "models must cover the same rows"
                y, p, pred = _arrays(g)
                res = m.with_ci(y, p, pred, idx)
                metric_rows.append(
                    {
                        "tolerance_days": t,
                        "scope": scope,
                        "model_type": mt,
                        "n": len(g),
                        "n_late": int(y.sum()),
                        "prevalence": float(y.mean()),
                        "threshold": float(g["threshold"].iloc[0]),
                        **m.summarise(res),
                    }
                )
            y, p_x, _ = _arrays(by_model["xgboost"])
            for b in BASELINES:
                d = m.paired_difference(y, p_x, by_model[b]["probability_late"].to_numpy(), idx)
                comp_rows.append(
                    {
                        "tolerance_days": t,
                        "scope": scope,
                        "comparison": f"xgboost - {b}",
                        "auc_pr_difference": d["estimate"],
                        "ci_low": d["ci_low"],
                        "ci_high": d["ci_high"],
                        "xgboost_better": d["a_better"],
                        "baseline_better": d["b_better"],
                        "n_resamples": d["n_resamples"],
                    }
                )
    return pd.DataFrame(metric_rows), pd.DataFrame(comp_rows)


def reliability_rows(preds: pd.DataFrame) -> pd.DataFrame:
    """Reliability-diagram bins per (tolerance, model), pooled over projects."""
    out = []
    for (t, mt), g in preds.groupby(["tolerance_days", "model_type"]):
        y, p, _ = _arrays(g)
        out += [{"tolerance_days": t, "model_type": mt, **r} for r in m.reliability(y, p)]
    return pd.DataFrame(out)


def pr_curve_rows(preds: pd.DataFrame) -> pd.DataFrame:
    """Precision-recall curve points per (tolerance, model), thinned to at most ~200 points."""
    out = []
    for (t, mt), g in preds.groupby(["tolerance_days", "model_type"]):
        y, p, _ = _arrays(g)
        prec, rec, _ = precision_recall_curve(y, p)
        step = max(1, len(prec) // 200)
        out += [
            {"tolerance_days": t, "model_type": mt, "recall": float(r), "precision": float(q)}
            for q, r in list(zip(prec, rec, strict=True))[::step]
        ]
    return pd.DataFrame(out)


# ---- sensitivity analyses (§7a) ------------------------------------------------------------


def _xgb_doc(db: Database, t: int) -> dict:
    return db.models.find_one({"model_type": "xgboost", "tolerance_days": t, "current": True})


def _refit_scores(train: pd.DataFrame, test: pd.DataFrame, params: dict, t: int) -> np.ndarray:
    known = known_before(train, CUTOFF).to_numpy()
    X = train[list(FEATURE_NAMES)].to_numpy(float)[known]
    y = train[f"late_{t}d"].to_numpy(int)[known]
    model = build_model("xgboost", params, y).fit(X, y)
    return raw_score(model, test[list(FEATURE_NAMES)].to_numpy(float))


def project_sensitivity(db: Database, table: pd.DataFrame, preds: pd.DataFrame) -> pd.DataFrame:
    """§7a analyses 2 (per-project model) and 4 (leave one project out), vs the pooled model."""
    dev = table[table["snapshot_time"] < CUTOFF]
    test = table[table["snapshot_time"] >= CUTOFF].sort_index()
    rows = []
    for t in LATE_TOLERANCE_DAYS:
        params = _xgb_doc(db, t)["params"]
        pooled = preds[
            (preds["tolerance_days"] == t) & (preds["model_type"] == "xgboost")
        ].set_index("issue_id")["probability_late"]
        for project in sorted(table["project"].unique()):
            te = test[test["project"] == project]
            y = te[f"late_{t}d"].to_numpy(int)
            p_pool = pooled.loc[te.index].to_numpy()
            idx = m.bootstrap_indices(len(te))
            for analysis, train in (
                ("per_project", dev[dev["project"] == project]),
                ("leave_one_project_out", dev[dev["project"] != project]),
            ):
                s = _refit_scores(train, te, params, t)
                d = m.paired_difference(y, s, p_pool, idx)
                rows.append(
                    {
                        "tolerance_days": t,
                        "project": project,
                        "analysis": analysis,
                        "n_train": int(known_before(train, CUTOFF).sum()),
                        "n_test": len(te),
                        "auc_pr_alternative": m.auc_pr(y, s),
                        "auc_pr_pooled": m.auc_pr(y, p_pool),
                        "difference": d["estimate"],
                        "ci_low": d["ci_low"],
                        "ci_high": d["ci_high"],
                        "alternative_better": d["a_better"],
                        "pooled_better": d["b_better"],
                    }
                )
    return pd.DataFrame(rows)


def calibration_sensitivity(
    db: Database, table: pd.DataFrame, preds: pd.DataFrame, cache_dir: Path
) -> pd.DataFrame:
    """§7a analysis 3: isotonic vs Platt calibration for the XGBoost models (test Brier, ECE)."""
    from schedule_guard.explain.explanations import load_xgb

    dev = development(table, TEST_CUTOFF)
    dev.index = (
        table[table["snapshot_time"] < CUTOFF].sort_values("snapshot_time", kind="stable").index
    )
    test = table[table["snapshot_time"] >= CUTOFF].sort_index()
    rows = []
    for t in LATE_TOLERANCE_DAYS:
        doc = _xgb_doc(db, t)
        key = search_cache_key(dev, "xgboost", t)
        if not (cache_dir / f"xgboost_{t}d_{key}.npz").exists():
            raise FileNotFoundError(f"no cached xgboost {t}d search ({key}); refusing to re-tune")
        res = load_or_search(cache_dir, dev, "xgboost", t, CUTOFF)
        oof = res.oof[doc["config_index"]]
        val = ~np.isnan(oof)
        iso = IsotonicRegression(out_of_bounds="clip", y_min=0, y_max=1).fit(
            oof[val], dev[f"late_{t}d"].to_numpy(int)[val]
        )
        s_test = raw_score(
            load_xgb(doc["artifact_path"]), test[list(FEATURE_NAMES)].to_numpy(float)
        )
        y = test[f"late_{t}d"].to_numpy(int)
        p_iso = iso.predict(s_test)
        p_platt = (
            preds[(preds["tolerance_days"] == t) & (preds["model_type"] == "xgboost")]
            .set_index("issue_id")["probability_late"]
            .loc[test.index]
            .to_numpy()
        )
        idx = m.bootstrap_indices(len(y))
        for name, p in (("platt", p_platt), ("isotonic", p_iso)):
            r = m.with_ci(y, p, p >= doc["threshold"], idx)
            rows.append(
                {
                    "tolerance_days": t,
                    "calibration": name,
                    **{
                        f"{k}{s}": r[k][f]
                        for k in ("brier", "ece", "auc_pr")
                        for s, f in (
                            ("", "estimate"),
                            ("_ci_low", "ci_low"),
                            ("_ci_high", "ci_high"),
                        )
                    },
                }
            )
    return pd.DataFrame(rows)
