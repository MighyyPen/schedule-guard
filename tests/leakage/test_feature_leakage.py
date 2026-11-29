"""Leakage: every registered feature is unchanged when everything after the snapshot changes.

For many simulated projects and snapshot times, features are computed in several alternative
futures (see ``world.py``). Each feature must have one value per snapshot across all futures.
The test is parametrised over the registry, so a new feature cannot skip it.
"""

import math
import random
from datetime import timedelta

import pytest
from tests.leakage.world import T0, simulate

from schedule_guard.config import RANDOM_SEED
from schedule_guard.features.build import features_for
from schedule_guard.features.context import Snapshot, build_context
from schedule_guard.features.history import delta_set_at
from schedule_guard.features.registry import FEATURE_NAMES

N_WORLDS = 12
N_FUTURES = 4
SNAPSHOTS_PER_WORLD = 8


def _same(a: float, b: float) -> bool:
    return (math.isnan(a) and math.isnan(b)) or a == b


def _cases():
    """(world seed, cut, snapshots) with snapshot times at or before the cut."""
    rng = random.Random(RANDOM_SEED)
    cases = []
    for w in range(N_WORLDS):
        cut = T0 + timedelta(days=rng.randint(60, 300), hours=rng.randint(0, 23))
        issues, changes, _, _ = simulate(w, cut, future_seed=0)
        snaps = []
        for i in rng.sample([i for i in issues if i["created"] <= cut], SNAPSHOTS_PER_WORLD):
            s = i["created"] + (cut - i["created"]) * rng.random()
            fv = [
                c for c in changes if c["issue_id"] == i["issue_id"] and c["field"] == "Fix Version"
            ]
            committed = tuple(sorted(delta_set_at(fv, i["fix_version_ids"], s))) or ("100",)
            snaps.append(Snapshot(i["issue_id"], s, committed))
        snaps.append(Snapshot(snaps[0].issue_id, cut, snaps[0].commitment_version_ids))
        cases.append((w, cut, snaps))
    return cases


CASES = _cases()


@pytest.fixture(scope="module")
def values():
    """feature name -> list of per-future value tuples, one per snapshot."""
    out: dict[str, list[tuple[float, ...]]] = {n: [] for n in FEATURE_NAMES}
    for w, cut, snaps in CASES:
        per_future = []
        for f in range(N_FUTURES):
            issues, changes, comments, labels = simulate(w, cut, future_seed=f + 1)
            ctx = build_context("S", issues, changes, comments, labels)
            per_future.append([features_for(ctx, snap) for snap in snaps])
        for k in range(len(snaps)):
            for n in FEATURE_NAMES:
                out[n].append(tuple(per_future[f][k][n] for f in range(N_FUTURES)))
    return out


def test_the_futures_really_differ() -> None:
    """Guard against a vacuous test: the simulated futures must change final state."""
    w, cut, _ = CASES[0]
    a = simulate(w, cut, future_seed=1)[0]
    b = simulate(w, cut, future_seed=2)[0]
    assert [i["fix_version_ids"] for i in a] != [i["fix_version_ids"] for i in b]
    assert [i["resolved"] for i in a] != [i["resolved"] for i in b]


@pytest.mark.parametrize("feature", FEATURE_NAMES)
def test_feature_depends_only_on_the_past(feature: str, values) -> None:
    for k, vals in enumerate(values[feature]):
        assert all(_same(v, vals[0]) for v in vals), (
            f"{feature} changed with the future at snapshot {k}: {vals}"
        )


def test_naive_final_state_would_leak() -> None:
    """Sanity check that the harness detects leakage: final fix versions vary by future."""
    w, cut, snaps = CASES[0]
    finals = set()
    for f in range(N_FUTURES):
        issues = {i["issue_id"]: i for i in simulate(w, cut, future_seed=f + 1)[0]}
        finals.add(tuple(len(issues[s.issue_id]["fix_version_ids"]) for s in snaps))
    assert len(finals) > 1
