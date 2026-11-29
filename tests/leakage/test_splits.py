"""Leakage: splits are time-ordered, the test period is untouched, and the embargo holds."""

from datetime import datetime, timedelta

import numpy as np
import pandas as pd

from schedule_guard.config import RANDOM_SEED
from schedule_guard.models.splits import (
    TEST_CUTOFF,
    development,
    final_training,
    is_test,
    known_before,
    validation_folds,
)


def frame(n: int = 2_000) -> pd.DataFrame:
    rng = np.random.default_rng(RANDOM_SEED)
    snap = pd.Timestamp("2015-01-01") + pd.to_timedelta(rng.integers(0, 365 * 6, n), unit="D")
    res = snap + pd.to_timedelta(rng.integers(1, 200, n), unit="D")
    dl = snap + pd.to_timedelta(rng.integers(1, 200, n), unit="D")
    return pd.DataFrame({"snapshot_time": snap, "resolved": res, "deadline": dl})


def test_test_period_is_disjoint_and_later() -> None:
    df = frame()
    test = df[is_test(df)]
    dev = development(df)
    assert len(test) + len(dev) == len(df)
    assert dev["snapshot_time"].max() < pd.Timestamp(TEST_CUTOFF) <= test["snapshot_time"].min()


def test_development_is_time_ordered() -> None:
    assert development(frame())["snapshot_time"].is_monotonic_increasing


def test_folds_are_expanding_ordered_and_embargoed() -> None:
    dev = development(frame())
    folds = validation_folds(dev)
    assert len(folds) == 4
    prev_val_end = None
    for f in folds:
        tr, va = dev.iloc[f.train], dev.iloc[f.validation]
        assert len(tr) and len(va)
        assert tr["snapshot_time"].max() < f.boundary <= va["snapshot_time"].min()
        assert va["snapshot_time"].max() < f.end
        assert known_before(tr, f.boundary).all()  # embargo: outcome known before validation
        assert not set(f.train) & set(f.validation)
        if prev_val_end is not None:
            assert f.boundary == prev_val_end  # blocks are contiguous
        prev_val_end = f.end
    assert folds[-1].end == pd.Timestamp(TEST_CUTOFF)
    assert all(len(a.train) <= len(b.train) for a, b in zip(folds, folds[1:], strict=False))


def test_embargo_removes_rows_unresolved_at_the_boundary() -> None:
    b = datetime(2019, 1, 1)
    df = pd.DataFrame({
        "snapshot_time": [b - timedelta(days=30)] * 3,
        "resolved": [b - timedelta(days=1), b + timedelta(days=1), b - timedelta(days=1)],
        "deadline": [b - timedelta(days=2), b - timedelta(days=2), b + timedelta(days=5)],
    })  # fmt: skip
    assert known_before(df, b).tolist() == [True, False, False]


def test_final_training_excludes_test_and_unknown_outcomes() -> None:
    df = frame()
    tr = final_training(df)
    assert (tr["snapshot_time"] < pd.Timestamp(TEST_CUTOFF)).all()
    assert known_before(tr, TEST_CUTOFF).all()
    assert len(tr) < len(development(df))
