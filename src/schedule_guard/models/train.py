"""Stage 5: tune, select, calibrate and fit each model type at each tolerance.

Follows ``docs/evaluation_protocol.md`` §2–§4:

1. Every search configuration is scored on the 4 time-ordered validation folds (embargoed).
2. The configuration with the best mean AUC-PR is selected.
3. Platt calibration and the F1 threshold are fitted on that configuration's pooled out-of-fold
   (OOF) validation scores.
4. The final model is refitted on development rows whose outcome was known before the test
   cutoff.

:func:`select_and_fit` only ever receives **development** rows. Test rows are scored afterwards
by :func:`score`, and nothing computed from them feeds back into any choice above
(``tests/leakage/test_training_ignores_test.py``).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.base import ClassifierMixin
from sklearn.metrics import average_precision_score

from schedule_guard.config import RANDOM_SEED
from schedule_guard.features.registry import FEATURE_NAMES
from schedule_guard.labels.late import LABEL_VERSION
from schedule_guard.models.calibrate import Platt, f1_threshold, fit_platt, raw_score
from schedule_guard.models.search import build_model, sample_configs
from schedule_guard.models.splits import Fold, known_before, validation_folds

SHORT = {"xgboost": "xgb", "logistic_regression": "lr", "random_forest": "rf", "prevalence": "prev"}


@dataclass
class SearchResult:
    """Scores of every configuration and the OOF validation scores of each."""

    configs: list[dict[str, Any] | None]
    fold_auc_pr: np.ndarray  # (n_configs, n_folds)
    oof: np.ndarray  # (n_configs, n_dev); NaN outside validation blocks

    @property
    def mean_auc_pr(self) -> np.ndarray:
        return self.fold_auc_pr.mean(axis=1)

    @property
    def best(self) -> int:
        """Index of the best mean AUC-PR (ties: the earliest configuration)."""
        return int(np.argmax(self.mean_auc_pr))


@dataclass
class TrainedModel:
    """A selected, calibrated and refitted model, with everything needed to trace it."""

    model_type: str
    tolerance_days: int
    model_version: str
    params: dict[str, Any] | None
    config_index: int
    cv_auc_pr: list[float]
    platt: Platt
    threshold: float
    oof_f1: float
    n_train_final: int
    model: ClassifierMixin = field(repr=False)
    oof_scores: np.ndarray = field(repr=False)  # raw OOF scores for the dev rows
    search: SearchResult = field(repr=False)

    @property
    def cv_auc_pr_mean(self) -> float:
        return float(np.mean(self.cv_auc_pr))


def search(
    model_type: str,
    X: np.ndarray,
    y: np.ndarray,
    folds: Sequence[Fold],
    configs: Sequence[dict[str, Any] | None],
    n_jobs: int = 4,
    progress: Callable[[str], None] | None = None,
) -> SearchResult:
    """Score every configuration on every fold (development rows only)."""
    auc = np.zeros((len(configs), len(folds)))
    oof = np.full((len(configs), len(y)), np.nan)
    for c, params in enumerate(configs):
        for k, f in enumerate(folds):
            m = build_model(model_type, params, y[f.train], n_jobs).fit(X[f.train], y[f.train])
            s = raw_score(m, X[f.validation])
            oof[c, f.validation] = s
            auc[c, k] = average_precision_score(y[f.validation], s)
        if progress:
            progress(f"{model_type} config {c + 1}/{len(configs)} mean AUC-PR {auc[c].mean():.4f}")
    return SearchResult(list(configs), auc, oof)


def model_version(
    model_type: str, tolerance: int, params: dict | None, train_ids: Sequence[str]
) -> str:
    """Deterministic version: same inputs give the same id on any machine or run."""
    ids_hash = hashlib.sha256("\n".join(sorted(train_ids)).encode()).hexdigest()
    spec = json.dumps(
        {
            "type": model_type,
            "tolerance": tolerance,
            "params": params,
            "features": list(FEATURE_NAMES),
            "label": LABEL_VERSION,
            "seed": RANDOM_SEED,
            "train": ids_hash,
        },
        sort_keys=True,
        default=str,
    )
    digest = hashlib.sha256(spec.encode()).hexdigest()[:8]
    return f"{SHORT[model_type]}-{LABEL_VERSION}-{tolerance}d-{digest}"


def select_and_fit(
    dev: pd.DataFrame,
    model_type: str,
    tolerance: int,
    cutoff: pd.Timestamp,
    search_result: SearchResult | None = None,
    n_jobs: int = 4,
    progress: Callable[[str], None] | None = None,
) -> TrainedModel:
    """Tune (unless ``search_result`` is given), select, calibrate and refit one model.

    ``dev`` must contain development rows only, in snapshot-time order (``splits.development``).
    """
    if (dev["snapshot_time"] >= cutoff).any():
        raise ValueError("select_and_fit received rows from the test period")
    X = dev[list(FEATURE_NAMES)].to_numpy(dtype=float)
    y = dev[f"late_{tolerance}d"].to_numpy(dtype=int)
    folds = validation_folds(dev, cutoff=cutoff.to_pydatetime())
    configs = [None] if model_type == "prevalence" else sample_configs(model_type)
    res = search_result or search(model_type, X, y, folds, configs, n_jobs, progress)

    c = res.best
    oof = res.oof[c]
    in_val = ~np.isnan(oof)
    # The prevalence baseline is a constant score equal to the training late rate (protocol
    # §3). Its OOF score takes one value per fold, and Platt fitted through those few points
    # extrapolates wildly, so it is left uncalibrated: p = sigmoid(logit(prevalence)).
    platt = Platt(1.0, 0.0) if model_type == "prevalence" else fit_platt(oof[in_val], y[in_val])
    threshold, f1 = f1_threshold(platt(oof[in_val]), y[in_val])

    final_mask = known_before(dev, cutoff).to_numpy()
    final_ids = dev.index[final_mask].astype(str).tolist()
    params = res.configs[c]
    model = build_model(model_type, params, y[final_mask], n_jobs).fit(X[final_mask], y[final_mask])
    return TrainedModel(
        model_type=model_type,
        tolerance_days=tolerance,
        model_version=model_version(model_type, tolerance, params, final_ids),
        params=params,
        config_index=c,
        cv_auc_pr=[float(v) for v in res.fold_auc_pr[c]],
        platt=platt,
        threshold=threshold,
        oof_f1=f1,
        n_train_final=int(final_mask.sum()),
        model=model,
        oof_scores=oof,
        search=res,
    )


def score(tm: TrainedModel, frame: pd.DataFrame) -> pd.DataFrame:
    """Raw score, calibrated probability and decision for each row of ``frame``."""
    s = raw_score(tm.model, frame[list(FEATURE_NAMES)].to_numpy(dtype=float))
    p = tm.platt(s)
    return pd.DataFrame(
        {"raw_score": s, "probability_late": p, "predicted_late": p >= tm.threshold},
        index=frame.index,
    )


def search_cache_key(dev: pd.DataFrame, model_type: str, tolerance: int) -> str:
    """Hash of everything a search depends on: data, configs, features, label, seed."""
    h = hashlib.sha256()
    h.update(pd.util.hash_pandas_object(dev[list(FEATURE_NAMES)], index=True).to_numpy().tobytes())
    h.update(dev[f"late_{tolerance}d"].to_numpy().tobytes())
    h.update(pd.util.hash_pandas_object(dev[["snapshot_time", "resolved", "deadline"]]).to_numpy())
    configs = [None] if model_type == "prevalence" else sample_configs(model_type)
    h.update(
        json.dumps(
            [model_type, tolerance, configs, LABEL_VERSION, RANDOM_SEED], default=str
        ).encode()
    )
    return h.hexdigest()[:16]


def load_or_search(
    cache_dir: Path,
    dev: pd.DataFrame,
    model_type: str,
    tolerance: int,
    cutoff: pd.Timestamp,
    n_jobs: int = 4,
    progress: Callable[[str], None] | None = None,
) -> SearchResult:
    """Run the search, or reuse a cached one with identical inputs."""
    key = search_cache_key(dev, model_type, tolerance)
    path = cache_dir / f"{model_type}_{tolerance}d_{key}.npz"
    configs = [None] if model_type == "prevalence" else sample_configs(model_type)
    if path.exists():
        z = np.load(path)
        return SearchResult(configs, z["auc"], z["oof"])
    X = dev[list(FEATURE_NAMES)].to_numpy(dtype=float)
    y = dev[f"late_{tolerance}d"].to_numpy(dtype=int)
    folds = validation_folds(dev, cutoff=cutoff.to_pydatetime())
    res = search(model_type, X, y, folds, configs, n_jobs, progress)
    cache_dir.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(path, auc=res.fold_auc_pr, oof=res.oof)
    return res


def train_all(
    table: pd.DataFrame,
    model_types: Sequence[str],
    tolerances: Sequence[int],
    cutoff: pd.Timestamp,
    cache_dir: Path | None = None,
    n_jobs: int = 4,
    progress: Callable[[str], None] | None = None,
) -> list[TrainedModel]:
    """Train every (model type, tolerance) from the full table; test rows are dropped first."""
    from schedule_guard.models.splits import development

    dev = development(table, cutoff.to_pydatetime())
    dev = dev.set_index(
        table.loc[table["snapshot_time"] < cutoff].sort_values("snapshot_time", kind="stable").index
    )
    out = []
    for t in tolerances:
        for m in model_types:
            res = (
                load_or_search(cache_dir, dev, m, t, cutoff, n_jobs, progress)
                if cache_dir is not None
                else None
            )
            out.append(select_and_fit(dev, m, t, cutoff, res, n_jobs, progress))
    return out


def prediction_records(
    tm: TrainedModel, table: pd.DataFrame, cutoff: pd.Timestamp, created_at: Any
) -> list[dict[str, Any]]:
    """``predictions`` documents (field contract, ADR 0005) for validation and test rows.

    Validation rows get their out-of-fold score from model selection; test rows get the final
    model's score. Training-only rows (before the first validation block) get none, because
    in-sample scores would be misleading.
    """
    from schedule_guard.models.display import display_id

    ordered = table.loc[table["snapshot_time"] < cutoff].sort_values("snapshot_time", kind="stable")
    val_mask = ~np.isnan(tm.oof_scores)
    parts = [("validation", ordered.loc[val_mask], tm.oof_scores[val_mask])]
    test = table.loc[table["snapshot_time"] >= cutoff]
    if len(test):
        parts.append(("test", test, score(tm, test)["raw_score"].to_numpy()))
    recs = []
    for split, rows, s in parts:
        p = tm.platt(s)
        for (iid, r), prob in zip(rows.iterrows(), p, strict=True):
            recs.append(
                {
                    "_id": f"{iid}|{tm.model_version}|{tm.tolerance_days}",
                    "issue_id": str(iid),
                    "display_id": display_id(str(iid), r["project"]),
                    "project": r["project"],
                    "model_version": tm.model_version,
                    "model_type": tm.model_type,
                    "tolerance_days": int(tm.tolerance_days),
                    "snapshot_time": r["snapshot_time"].to_pydatetime(),
                    "split": split,
                    "probability_late": float(prob),
                    "threshold": float(tm.threshold),
                    "predicted_late": bool(prob >= tm.threshold),
                    "actual_late": bool(r[f"late_{tm.tolerance_days}d"]),
                    "created_at": created_at,
                }
            )
    return recs
