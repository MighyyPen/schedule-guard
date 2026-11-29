"""Leakage: every label's deadline was set before the outcome and before the deadline passed.

The prediction snapshot is placed at or after ``deadline_set_at`` (stage 4), so these properties
guarantee there is always a moment where the deadline is known and the outcome is not.
Checked on randomly generated issues (fixed seed) as well as targeted cases.
"""

import random
from datetime import datetime, timedelta

from schedule_guard.config import RANDOM_SEED
from schedule_guard.labels.late import Label, label_issue


def _random_issue(rng: random.Random) -> tuple[dict, list[dict], dict]:
    created = datetime(2018, 1, 1) + timedelta(hours=rng.randint(0, 20_000))
    resolved = created + timedelta(hours=rng.randint(-5, 6_000)) if rng.random() < 0.9 else None
    versions = {str(i): datetime(2018, 1, 1) + timedelta(days=rng.randint(0, 1200))
                for i in range(5)}  # fmt: skip
    changes = []
    state: set[str] = set(rng.sample(sorted(versions), rng.randint(0, 2)))
    initial = set(state)
    t = created
    for h in range(rng.randint(0, 4)):
        t += timedelta(hours=rng.randint(1, 3_000))
        v = rng.choice(sorted(versions))
        if v in state and rng.random() < 0.5:
            state.discard(v)
            changes.append({"field": "Fix Version", "at": t, "from": v, "to": None,
                            "history_id": str(h), "seq": 0})  # fmt: skip
        elif v not in state:
            state.add(v)
            changes.append({"field": "Fix Version", "at": t, "from": None, "to": v,
                            "history_id": str(h), "seq": 0})  # fmt: skip
    del initial
    issue = {"issue_id": "R:x", "project": "P", "created": created, "resolved": resolved,
             "resolution": rng.choice(["Done", "Fixed", "Duplicate"]),
             "fix_version_ids": sorted(state)}  # fmt: skip
    return issue, changes, versions


def test_deadline_always_set_before_resolution_and_before_deadline() -> None:
    rng = random.Random(RANDOM_SEED)
    labelled = 0
    for _ in range(2_000):
        issue, changes, versions = _random_issue(rng)
        out = label_issue(issue, changes, versions)
        if isinstance(out, Label):
            labelled += 1
            assert out.deadline_set_at < out.resolved
            assert out.deadline_set_at < out.deadline
            assert out.deadline_set_at >= issue["created"]
    assert labelled > 100  # the generator must actually exercise eligible issues


def test_assignment_exactly_at_resolution_is_excluded() -> None:
    r = datetime(2020, 2, 1)
    issue = {"issue_id": "R:1", "project": "P", "created": datetime(2020, 1, 1), "resolved": r,
             "resolution": "Done", "fix_version_ids": ["1"]}  # fmt: skip
    ch = [{"field": "Fix Version", "at": r, "from": None, "to": "1", "history_id": "1", "seq": 0}]
    assert label_issue(issue, ch, {"1": datetime(2020, 3, 1)}) == (
        "fix_version_set_at_or_after_resolution"
    )
