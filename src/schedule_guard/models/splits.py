"""Time-ordered splits with an embargo, exactly as fixed in ``docs/evaluation_protocol.md`` §2.

Pure functions over a frame with ``snapshot_time``, ``resolved`` and ``deadline`` columns. Rows
are never shuffled. A row may train a model that is evaluated from time ``b`` only if its outcome
was known before ``b`` (``resolved < b`` and ``deadline < b``).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

import numpy as np
import pandas as pd

#: Test period start (protocol §2). Fixed before any model was trained; changes need an ADR.
TEST_CUTOFF = datetime(2019, 7, 12)

#: Validation block boundaries, as quantiles of development snapshot times (protocol §2).
FOLD_QUANTILES: tuple[float, ...] = (0.6, 0.7, 0.8, 0.9)


@dataclass(frozen=True)
class Fold:
    """One expanding-window fold: positional indices into the development frame."""

    k: int
    boundary: pd.Timestamp  # validation starts here
    end: pd.Timestamp  # validation ends before here
    train: np.ndarray
    validation: np.ndarray


def known_before(df: pd.DataFrame, b: datetime | pd.Timestamp) -> pd.Series:
    """Rows whose late/on-time outcome was known before ``b`` (the embargo rule)."""
    b = pd.Timestamp(b)
    return (df["resolved"] < b) & (df["deadline"] < b)


def is_test(df: pd.DataFrame, cutoff: datetime = TEST_CUTOFF) -> pd.Series:
    """Rows in the held-out test period."""
    return df["snapshot_time"] >= pd.Timestamp(cutoff)


def development(df: pd.DataFrame, cutoff: datetime = TEST_CUTOFF) -> pd.DataFrame:
    """Rows before the test period, in snapshot-time order (index reset)."""
    dev = df.loc[~is_test(df, cutoff)].sort_values("snapshot_time", kind="stable")
    return dev.reset_index(drop=True)


def final_training(df: pd.DataFrame, cutoff: datetime = TEST_CUTOFF) -> pd.DataFrame:
    """Development rows usable to train the final model: outcome known before the cutoff."""
    dev = development(df, cutoff)
    return dev.loc[known_before(dev, cutoff)].reset_index(drop=True)


def validation_folds(
    dev: pd.DataFrame,
    quantiles: Sequence[float] = FOLD_QUANTILES,
    cutoff: datetime = TEST_CUTOFF,
) -> list[Fold]:
    """Expanding-window folds over ``dev`` (as returned by :func:`development`).

    Fold *k* validates on ``[q_k, q_{k+1})`` (the last fold runs to ``cutoff``). It trains on
    earlier rows whose outcome was known before ``q_k``.
    """
    t = dev["snapshot_time"]
    bounds = [pd.Timestamp(t.quantile(q)) for q in quantiles] + [pd.Timestamp(cutoff)]
    folds = []
    for k in range(len(quantiles)):
        b, e = bounds[k], bounds[k + 1]
        train = np.flatnonzero(((t < b) & known_before(dev, b)).to_numpy())
        val = np.flatnonzero(((t >= b) & (t < e)).to_numpy())
        folds.append(Fold(k, b, e, train, val))
    return folds
