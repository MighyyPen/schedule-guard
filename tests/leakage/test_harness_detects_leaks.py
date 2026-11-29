"""The leakage harness must catch leaks: plant three deliberate ones and expect each to fail.

Without this, a harness that compared nothing (or simulated futures that never differ) would
pass every feature. Each mutation is undone by ``monkeypatch`` after the test.
"""

import pytest
from tests.leakage.test_feature_leakage import CASES, N_FUTURES, _same, simulate

import schedule_guard.features.build as fb
import schedule_guard.features.context as cx
import schedule_guard.features.issue_attributes as ia
from schedule_guard.features.context import build_context


def _leaking(features: list[str]) -> set[str]:
    bad: set[str] = set()
    for w, cut, snaps in CASES:
        per = []
        for f in range(N_FUTURES):
            issues, changes, comments, labels = simulate(w, cut, future_seed=f + 1)
            ctx = build_context("S", issues, changes, comments, labels)
            per.append([fb.features_for(ctx, s) for s in snaps])
        for k in range(len(snaps)):
            for n in features:
                vals = [per[f][k][n] for f in range(N_FUTURES)]
                if not all(_same(v, vals[0]) for v in vals):
                    bad.add(n)
    return bad


def test_real_features_do_not_leak() -> None:
    assert _leaking(["n_components", "project_open_issues", "project_late_rate_90d"]) == set()


def test_catches_final_state_attribute(monkeypatch: pytest.MonkeyPatch) -> None:
    real = ia.issue_attributes

    def leaky(ctx, snap, s):
        out = real(ctx, snap, s)
        out["n_components"] = float(len(ctx.issues[snap.issue_id].get("components") or []))
        return out

    monkeypatch.setattr(fb, "GROUPS", tuple(leaky if g is real else g for g in fb.GROUPS))
    assert "n_components" in _leaking(["n_components"])


def test_catches_final_resolution_date(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        cx, "resolution_periods", lambda changes, final: [(final, None)] if final else []
    )
    assert {"project_open_issues", "release_open_issues"} <= _leaking(
        ["project_open_issues", "release_open_issues"]
    )


def test_catches_outcomes_not_yet_known(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        cx.KnownOutcomes, "late_counts",
        lambda self, s, exclude, known_after=None: (len(self.known), int(self.late.sum())),
    )  # fmt: skip
    assert {"project_late_rate_90d", "assignee_past_late_rate"} <= _leaking(
        ["project_late_rate_90d", "assignee_past_late_rate"]
    )
