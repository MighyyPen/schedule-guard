"""Supplementary analyses (evaluation protocol §9 and §10): pure functions over data frames.

Nothing here touches the database or scores the test period. The scripts in
``reports/stage9_supplementary/`` load stored records, call these functions and write CSVs.

- ``error_table`` / ``error_cases``: confusion counts and the largest errors, from stored test
  predictions and stored explanations (§10.1).
- ``explanation_quality``: completeness, consistency and readability proxy of the stored
  explanations (§9).
- ``drift_table`` / ``recency_check``: late rate by half-year and a full-history versus
  recent-window comparison, on development validation folds only (§10.2).
- ``stability_check``: how much the SHAP explanations change when the selected XGBoost model is
  retrained with other seeds, on one development validation fold only (§11).
- ``plausibility``: how much of the model's global importance falls on features that the
  literature review supports, from stored global importance and the committed evidence table
  (§12).
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable, Mapping, Sequence
from itertools import combinations
from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import rankdata

from schedule_guard.config import RANDOM_SEED
from schedule_guard.evaluate import metrics as m
from schedule_guard.explain.shap_values import tree_shap
from schedule_guard.features.registry import FEATURE_NAMES
from schedule_guard.models.calibrate import raw_score
from schedule_guard.models.factory import default_model
from schedule_guard.models.search import build_model
from schedule_guard.models.splits import TEST_CUTOFF, Fold, known_before, validation_folds

TOP_K = 5

# ---- §10.1 error analysis -----------------------------------------------------------------


def error_table(preds: pd.DataFrame, model_type: str = "xgboost") -> pd.DataFrame:
    """Confusion counts and rates at the stored threshold, per tolerance and scope.

    ``preds`` has the columns of ``evaluate.final.load_test_predictions``. Scopes are ``all``
    and each project.
    """
    rows = []
    sub = preds[preds["model_type"] == model_type]
    for t, pt in sub.groupby("tolerance_days"):
        scopes = [("all", pt)] + [(p, g) for p, g in pt.groupby("project")]
        for scope, g in scopes:
            y = g["actual_late"].to_numpy(bool)
            pred = g["predicted_late"].to_numpy(bool)
            tp, fp, fn, tn = m._confusion(y, pred)
            rows.append(
                {
                    "tolerance_days": int(t),
                    "scope": scope,
                    "n": len(g),
                    "tp": tp,
                    "fp": fp,
                    "fn": fn,
                    "tn": tn,
                    "flagged_share": (tp + fp) / len(g),
                    "precision": tp / (tp + fp) if tp + fp else 0.0,
                    "recall": tp / (tp + fn) if tp + fn else 0.0,
                    "false_positive_rate": fp / (fp + tn) if fp + tn else 0.0,
                    "false_negative_rate": fn / (fn + tp) if fn + tp else 0.0,
                }
            )
    return pd.DataFrame(rows)


def _top_factors(doc: dict[str, Any], k: int = 3) -> str:
    items = sorted(doc["contributions"], key=lambda c: c["rank"])[:k]
    return "; ".join(f"{c['feature']} ({c['shap']:+.3f})" for c in items)


def error_cases(
    preds: pd.DataFrame,
    explanations: Sequence[dict[str, Any]],
    n: int = 10,
    model_type: str = "xgboost",
) -> pd.DataFrame:
    """The ``n`` most confident false positives and false negatives per tolerance.

    "Most confident" means the largest calibrated probability among false positives and the
    smallest among false negatives. Each row carries the three largest SHAP factors. The list is
    descriptive: it is not used to change any model, feature or threshold.
    """
    by_key = {(d["issue_id"], d["tolerance_days"]): d for d in explanations}
    sub = preds[preds["model_type"] == model_type]
    out = []
    for t, pt in sub.groupby("tolerance_days"):
        fp = pt[pt["predicted_late"].astype(bool) & ~pt["actual_late"].astype(bool)]
        fn = pt[~pt["predicted_late"].astype(bool) & pt["actual_late"].astype(bool)]
        for kind, g, asc in (("false_positive", fp, False), ("false_negative", fn, True)):
            for _, r in g.sort_values("probability_late", ascending=asc).head(n).iterrows():
                doc = by_key.get((r["issue_id"], int(t)))
                out.append(
                    {
                        "tolerance_days": int(t),
                        "kind": kind,
                        "issue_id": r["issue_id"],
                        "project": r["project"],
                        "probability_late": float(r["probability_late"]),
                        "top_factors": _top_factors(doc) if doc else "",
                    }
                )
    return pd.DataFrame(out)


def error_factor_summary(
    preds: pd.DataFrame, explanations: Iterable[dict[str, Any]], model_type: str = "xgboost"
) -> pd.DataFrame:
    """How often each feature is the top factor, among TP, FP, FN and TN (per tolerance)."""
    sub = preds[preds["model_type"] == model_type]
    kind = {}
    for r in sub.itertuples():
        a, p = bool(r.actual_late), bool(r.predicted_late)
        kind[(r.issue_id, int(r.tolerance_days))] = (
            "tp" if a and p else "fp" if p else "fn" if a else "tn"
        )
    rows = []
    for d in explanations:
        k = kind.get((d["issue_id"], d["tolerance_days"]))
        if k is None:
            continue
        top = min(d["contributions"], key=lambda c: c["rank"])["feature"]
        rows.append({"tolerance_days": d["tolerance_days"], "outcome": k, "top_factor": top})
    df = pd.DataFrame(rows, columns=["tolerance_days", "outcome", "top_factor"])
    if df.empty:
        return df.assign(n=[])
    g = df.groupby(["tolerance_days", "outcome", "top_factor"]).size().rename("n").reset_index()
    g["share_of_outcome"] = g["n"] / g.groupby(["tolerance_days", "outcome"])["n"].transform("sum")
    return g.sort_values(["tolerance_days", "outcome", "n"], ascending=[True, True, False])


# ---- §9 explanation quality ---------------------------------------------------------------


def completeness(doc: dict[str, Any]) -> float:
    """Sum of |SHAP| of the statements shown over the sum of |SHAP| of all contributions."""
    total = sum(abs(c["shap"]) for c in doc["contributions"])
    shown = sum(abs(s["shap"]) for s in doc["statements"])
    return shown / total if total > 0 else float("nan")


def _top_features(doc: dict[str, Any], k: int = TOP_K) -> list[str]:
    return [c["feature"] for c in sorted(doc["contributions"], key=lambda c: c["rank"])[:k]]


def explanation_quality(explanations: Sequence[dict[str, Any]]) -> dict[str, pd.DataFrame]:
    """Completeness, consistency and readability proxy exactly as defined in protocol §9."""
    comp = pd.DataFrame(
        {
            "tolerance_days": [d["tolerance_days"] for d in explanations],
            "completeness": [completeness(d) for d in explanations],
        }
    )
    comp_rows = []
    for t, g in comp.groupby("tolerance_days"):
        v = g["completeness"].dropna()
        comp_rows.append(
            {
                "tolerance_days": int(t),
                "n": len(v),
                "mean": v.mean(),
                "median": v.median(),
                "p25": v.quantile(0.25),
                "p75": v.quantile(0.75),
            }
        )

    by_issue: dict[str, dict[int, dict[str, Any]]] = {}
    for d in explanations:
        by_issue.setdefault(d["issue_id"], {})[d["tolerance_days"]] = d
    cons_rows = []
    tolerances = sorted({d["tolerance_days"] for d in explanations})
    for a, b in combinations(tolerances, 2):
        overlap, same_top, n = [], [], 0
        for docs in by_issue.values():
            if a in docs and b in docs:
                ta, tb = _top_features(docs[a]), _top_features(docs[b])
                overlap.append(len(set(ta) & set(tb)) / TOP_K)
                same_top.append(ta[0] == tb[0])
                n += 1
        cons_rows.append(
            {
                "pair": f"{a} vs {b}",
                "n_issues": n,
                "top5_overlap_mean": float(np.mean(overlap)) if n else float("nan"),
                "same_top_factor": float(np.mean(same_top)) if n else float("nan"),
            }
        )

    read_rows = []
    for t in tolerances:
        texts = [
            s["text"] for d in explanations if d["tolerance_days"] == t for s in d["statements"]
        ]
        read_rows.append(
            {
                "tolerance_days": t,
                "n_statements": len(texts),
                "words_per_statement": float(np.mean([len(x.split()) for x in texts]))
                if texts
                else float("nan"),
                "characters_per_statement": float(np.mean([len(x) for x in texts]))
                if texts
                else float("nan"),
                "example": texts[0] if texts else "",
            }
        )
    return {
        "completeness": pd.DataFrame(comp_rows),
        "consistency": pd.DataFrame(cons_rows),
        "readability": pd.DataFrame(read_rows),
    }


# ---- §10.2 drift and recency (development only) -------------------------------------------


def drift_table(table: pd.DataFrame, tolerance: int = 0, cutoff=TEST_CUTOFF) -> pd.DataFrame:
    """Late rate and issue count per project and half-year, development rows only."""
    dev = table[table["snapshot_time"] < pd.Timestamp(cutoff)].copy()
    t = dev["snapshot_time"]
    dev["half_year"] = t.dt.year.astype(str) + np.where(t.dt.month <= 6, "-H1", "-H2")
    g = dev.groupby(["project", "half_year"])[f"late_{tolerance}d"]
    return g.agg(n="size", late_rate="mean").reset_index()


def _fit_score(
    train: pd.DataFrame, test: pd.DataFrame, tolerance: int, factory: Callable = default_model
) -> np.ndarray:
    y = train[f"late_{tolerance}d"].to_numpy(int)
    model = factory("xgboost", y).fit(train[list(FEATURE_NAMES)].to_numpy(float), y)
    return raw_score(model, test[list(FEATURE_NAMES)].to_numpy(float))


def recency_check(
    dev: pd.DataFrame,
    project: str,
    tolerance: int = 0,
    windows_days: Sequence[int] = (365, 730),
    folds: Sequence[Fold] | None = None,
    factory: Callable = default_model,
    min_train: int = 50,
) -> pd.DataFrame:
    """Does restricting training to recent issues help one project? Development folds only.

    ``dev`` is the output of ``splits.development``. For each validation fold, a pooled
    XGBoost trained on all earlier known rows is compared with the same model trained on rows
    whose snapshot is within ``window`` days before the fold boundary, scored on the
    ``project`` rows of the fold. Default parameters are used (no tuning), the same for both
    arms. AUC-PR difference with a paired bootstrap interval.
    """
    if (dev["snapshot_time"] >= pd.Timestamp(TEST_CUTOFF)).any():
        raise ValueError("recency_check received rows from the test period")
    folds = folds if folds is not None else validation_folds(dev)
    rows = []
    for f in folds:
        val = dev.iloc[f.validation]
        val = val[val["project"] == project]
        y = val[f"late_{tolerance}d"].to_numpy(int)
        if len(val) < 20 or y.sum() == 0 or y.sum() == len(y):
            continue
        full = dev.iloc[f.train]
        s_full = _fit_score(full, val, tolerance, factory)
        idx = m.bootstrap_indices(len(val), b=1000)
        for w in windows_days:
            recent = full[full["snapshot_time"] >= f.boundary - pd.Timedelta(days=w)]
            if len(recent) < min_train or recent[f"late_{tolerance}d"].nunique() < 2:
                continue
            s_rec = _fit_score(recent, val, tolerance, factory)
            d = m.paired_difference(y, s_rec, s_full, idx)
            rows.append(
                {
                    "project": project,
                    "tolerance_days": tolerance,
                    "fold": f.k,
                    "window_days": w,
                    "n_train_full": len(full),
                    "n_train_recent": len(recent),
                    "n_validation": len(val),
                    "auc_pr_full": m.auc_pr(y, s_full),
                    "auc_pr_recent": m.auc_pr(y, s_rec),
                    "difference_recent_minus_full": d["estimate"],
                    "ci_low": d["ci_low"],
                    "ci_high": d["ci_high"],
                }
            )
    return pd.DataFrame(rows)


# ---- §11 seed stability (development only) ------------------------------------------------

STABILITY_SEEDS: tuple[int, ...] = (
    RANDOM_SEED,
    RANDOM_SEED + 1,
    RANDOM_SEED + 2,
    RANDOM_SEED + 3,
    RANDOM_SEED + 4,
)
STABILITY_SAMPLE = 2_000


def selected_xgb_params(tuning: pd.DataFrame, tolerance: int) -> dict[str, Any]:
    """Selected XGBoost parameters for ``tolerance`` from ``tuning_results.csv`` (committed)."""
    row = tuning[
        (tuning["model_type"] == "xgboost")
        & (tuning["tolerance_days"] == tolerance)
        & (tuning["selected"].astype(str) == "True")
    ]
    if len(row) != 1:
        raise ValueError(f"expected one selected xgboost row for {tolerance} days, got {len(row)}")
    return json.loads(row.iloc[0]["params"])


def _pairwise(per_seed: Sequence[np.ndarray], fn: Callable[[np.ndarray, np.ndarray], np.ndarray]):
    """Mean over seed pairs of ``fn(a, b)`` (one value per row)."""
    vals = [fn(a, b) for a, b in combinations(per_seed, 2)]
    return np.mean(vals, axis=0)


def _row_spearman(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    ra, rb = rankdata(a, axis=1), rankdata(b, axis=1)
    ra = ra - ra.mean(axis=1, keepdims=True)
    rb = rb - rb.mean(axis=1, keepdims=True)
    den = np.sqrt((ra**2).sum(axis=1) * (rb**2).sum(axis=1))
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(den > 0, (ra * rb).sum(axis=1) / den, np.nan)


def stability_check(
    dev: pd.DataFrame,
    params: Mapping[str, Any],
    tolerance: int,
    seeds: Sequence[int] = STABILITY_SEEDS,
    n_sample: int = STABILITY_SAMPLE,
    fold: int = -1,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Seed stability of TreeSHAP explanations on one development validation fold (§11).

    ``dev`` is the output of ``splits.development``. The selected XGBoost configuration is
    retrained with each seed on the rows known before the fold starts, and a fixed random sample
    of the fold's rows is explained by every model. Per row, over all seed pairs: the share of
    the five largest factors in common, whether the largest factor is the same, and the Spearman
    correlation of |SHAP| over all features. Returns ``(summary, per_seed_models)``.
    """
    if (dev["snapshot_time"] >= pd.Timestamp(TEST_CUTOFF)).any():
        raise ValueError("stability_check received rows from the test period")
    f = validation_folds(dev)[fold]
    train, val = dev.iloc[f.train], dev.iloc[f.validation]
    if len(val) > n_sample:
        val = val.iloc[
            np.sort(np.random.default_rng(RANDOM_SEED).choice(len(val), n_sample, replace=False))
        ]
    y = train[f"late_{tolerance}d"].to_numpy(int)
    yv = val[f"late_{tolerance}d"].to_numpy(int)
    X, Xv = train[list(FEATURE_NAMES)].to_numpy(float), val[list(FEATURE_NAMES)].to_numpy(float)
    shaps, model_rows = [], []
    for seed in seeds:
        model = build_model("xgboost", dict(params), y).set_params(random_state=seed).fit(X, y)
        res = tree_shap(model, Xv)
        shaps.append(np.abs(res.values))
        model_rows.append(
            {
                "tolerance_days": tolerance,
                "seed": seed,
                "n_train": len(train),
                "n_explained": len(val),
                "auc_pr": m.auc_pr(yv, raw_score(model, Xv))
                if 0 < yv.sum() < len(yv)
                else float("nan"),
                "max_additivity_error": float(res.additivity_error.max()),
            }
        )
    tops = [np.argsort(-a, axis=1, kind="stable")[:, :TOP_K] for a in shaps]

    def overlap(a, b):
        return np.array([len(set(x) & set(y_)) / TOP_K for x, y_ in zip(a, b, strict=True)])

    per_row = {
        "top5_overlap": _pairwise(tops, overlap),
        "same_top_factor": _pairwise([t[:, 0] for t in tops], lambda a, b: (a == b).astype(float)),
        "spearman_abs_shap": _pairwise(shaps, _row_spearman),
    }
    rows = []
    for name, v in per_row.items():
        v = v[~np.isnan(v)]
        rows.append(
            {
                "tolerance_days": tolerance,
                "measure": name,
                "n_issues": len(v),
                "n_seeds": len(seeds),
                "mean": float(v.mean()),
                "p25": float(np.percentile(v, 25)),
                "median": float(np.median(v)),
                "p75": float(np.percentile(v, 75)),
            }
        )
    return pd.DataFrame(rows), pd.DataFrame(model_rows)


# ---- §12 plausibility ---------------------------------------------------------------------

PLAUSIBILITY_TOP_K = 10
# Rule A of the literature workbook (fixed in §12 before the analysis ran).
STRONG_MIN_STUDIES = 3
STRONG_MIN_TIME_AWARE = 2
MODERATE_MIN_STUDIES = 2


def evidence_grade(n_studies: int, n_time_aware: int) -> str:
    """Grade of the literature evidence for one feature (Rule A, protocol §12)."""
    if n_studies >= STRONG_MIN_STUDIES and n_time_aware >= STRONG_MIN_TIME_AWARE:
        return "strong"
    if n_studies >= MODERATE_MIN_STUDIES:
        return "moderate"
    if n_studies >= 1:
        return "weak"
    return "none"


def plausibility(
    importance: pd.DataFrame, evidence: pd.DataFrame, top_k: int = PLAUSIBILITY_TOP_K
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Agreement between global SHAP importance and the literature evidence grades.

    ``importance``: ``tolerance_days, feature, mean_abs_shap``. ``evidence``: ``feature, in_scope,
    n_studies, n_time_aware`` (``in_scope`` is False for features with no literature to cite, the
    project indicators). Only in-scope features are ranked. Returns ``(summary, detail)``; the
    summary has one row per tolerance. No pass mark is set here or later.
    """
    ev = evidence.copy()
    ev["in_scope"] = ev["in_scope"].astype(bool)
    ev = ev[ev["in_scope"]].copy()
    ev["grade"] = [
        evidence_grade(int(n), int(t))
        for n, t in zip(ev["n_studies"], ev["n_time_aware"], strict=True)
    ]
    detail_rows, summary_rows = [], []
    for tol, g in importance.groupby("tolerance_days"):
        d = g.merge(ev, on="feature", how="inner")
        if len(d) != len(ev):
            raise ValueError(f"tolerance {tol}: {len(d)} features matched, expected {len(ev)}")
        d = d.sort_values("mean_abs_shap", ascending=False).reset_index(drop=True)
        d["rank_in_scope"] = np.arange(1, len(d) + 1)
        top = d.head(top_k)
        rho = d["mean_abs_shap"].rank().corr(d["n_studies"].rank())
        summary_rows.append(
            {
                "tolerance_days": tol,
                "features_in_scope": len(d),
                "top_k": top_k,
                "top_strong": int((top["grade"] == "strong").sum()),
                "top_strong_or_moderate": int(top["grade"].isin(["strong", "moderate"]).sum()),
                "top_none": int((top["grade"] == "none").sum()),
                "share_of_importance_on_strong": float(
                    d.loc[d["grade"] == "strong", "mean_abs_shap"].sum() / d["mean_abs_shap"].sum()
                ),
                "share_of_importance_on_none": float(
                    d.loc[d["grade"] == "none", "mean_abs_shap"].sum() / d["mean_abs_shap"].sum()
                ),
                "spearman_importance_vs_n_studies": float(rho),
                "all_features_strong": int((d["grade"] == "strong").sum()),
                "all_features_strong_or_moderate": int(
                    d["grade"].isin(["strong", "moderate"]).sum()
                ),
            }
        )
        detail_rows.append(
            d[
                [
                    "tolerance_days",
                    "rank_in_scope",
                    "feature",
                    "mean_abs_shap",
                    "n_studies",
                    "n_time_aware",
                    "grade",
                ]
            ]
        )
    return pd.DataFrame(summary_rows), pd.concat(detail_rows, ignore_index=True)


__all__ = [
    "error_table",
    "error_cases",
    "error_factor_summary",
    "completeness",
    "explanation_quality",
    "drift_table",
    "recency_check",
    "stability_check",
    "selected_xgb_params",
    "evidence_grade",
    "plausibility",
    "known_before",
]


# ---- §14 deletion fidelity (development only) ---------------------------------------------

FIDELITY_KS: tuple[int, ...] = (1, 3, 5)
FIDELITY_SAMPLE = 500
FIDELITY_DRAWS = 20


def deletion_fidelity(
    dev: pd.DataFrame,
    params: Mapping[str, Any],
    tolerance: int,
    ks: Sequence[int] = FIDELITY_KS,
    n_sample: int = FIDELITY_SAMPLE,
    n_draws: int = FIDELITY_DRAWS,
    fold: int = -1,
) -> pd.DataFrame:
    """Deletion fidelity of TreeSHAP on one development validation fold (§14).

    The selected XGBoost configuration is trained on the rows known before the fold starts and a
    fixed random sample of the fold's rows is explained. For each ``k``, the ``k`` features with
    the largest |SHAP| of a row are "deleted" (set to the training median of that feature) and the
    change in the model's margin is recorded. The same is done with ``k`` features chosen at
    random (``n_draws`` draws per row, averaged). If the explanation is faithful, deleting the
    explained features should move the model more than deleting random features. Returns one row
    per ``k``. No pass mark is set.
    """
    if (dev["snapshot_time"] >= pd.Timestamp(TEST_CUTOFF)).any():
        raise ValueError("deletion_fidelity received rows from the test period")
    f = validation_folds(dev)[fold]
    train, val = dev.iloc[f.train], dev.iloc[f.validation]
    if len(val) > n_sample:
        val = val.iloc[
            np.sort(np.random.default_rng(RANDOM_SEED).choice(len(val), n_sample, replace=False))
        ]
    y = train[f"late_{tolerance}d"].to_numpy(int)
    X, Xv = train[list(FEATURE_NAMES)].to_numpy(float), val[list(FEATURE_NAMES)].to_numpy(float)
    model = build_model("xgboost", dict(params), y).set_params(random_state=RANDOM_SEED).fit(X, y)
    res = tree_shap(model, Xv)
    with np.errstate(all="ignore"):
        medians = np.nan_to_num(np.nanmedian(X, axis=0), nan=0.0)
    rank = np.argsort(-np.abs(res.values), axis=1, kind="stable")
    rng = np.random.default_rng(RANDOM_SEED)
    n, n_feat = Xv.shape

    def margin_after(cols: np.ndarray) -> np.ndarray:
        Xd = Xv.copy()
        rows = np.arange(n)[:, None]
        Xd[rows, cols] = medians[cols]
        return np.asarray(model.predict(Xd, output_margin=True), dtype=float)

    base = np.asarray(model.predict(Xv, output_margin=True), dtype=float)
    out = []
    for k in ks:
        top = np.abs(margin_after(rank[:, :k]) - base)
        rnd = np.zeros(n)
        for _ in range(n_draws):
            cols = np.argsort(rng.random((n, n_feat)), axis=1)[:, :k]
            rnd += np.abs(margin_after(cols) - base)
        rnd /= n_draws
        out.append(
            {
                "tolerance_days": tolerance,
                "k": k,
                "n_issues": n,
                "mean_abs_change_top_k": float(top.mean()),
                "mean_abs_change_random_k": float(rnd.mean()),
                "ratio_top_to_random": (
                    float(top.mean() / rnd.mean()) if rnd.mean() else float("nan")
                ),
                "share_issues_top_gt_random": float((top > rnd).mean()),
            }
        )
    return pd.DataFrame(out)
