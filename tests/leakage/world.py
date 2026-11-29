"""A small simulated Jira project for leakage tests.

``simulate(seed, cut, future_seed)`` produces records in the same shape as the clean
collections (``issues``, ``issue_changes``, ``comments``, ``labels``). Everything that happens at
or before ``cut`` depends only on ``seed``. Everything after ``cut`` also depends on
``future_seed``. That includes later changes, reopenings, resolutions, new issues and the
release dates of versions not yet released. Final-state fields are always the result of applying
every event, as in the real data, so they differ between futures.

A feature is leakage-free if its value at any snapshot ``s <= cut`` is the same in every future.
"""

from __future__ import annotations

import random
from datetime import datetime, timedelta

from schedule_guard.labels.late import Label, label_issue

T0 = datetime(2020, 1, 1)
PEOPLE = [f"{i:08d}-0000-4000-8000-000000000000" for i in range(6)]
TYPES = ["Bug", "Improvement", "Sub-task", "Task", "New Feature"]
PRIORITIES = ["Blocker", "Critical", "Major", "Minor", "Trivial"]
COMPONENTS = ["core", "api", "ui", "docs"]
LABEL_WORDS = ["perf", "regression", "ux", "triaged"]
VERSIONS = [str(v) for v in range(100, 106)]
STATUSES = ["Open", "In Progress", "Resolved", "Reopened"]


def _key(p: str) -> str:
    return f"<<|author_key|{p}|>>"


def simulate(seed: int, cut: datetime, future_seed: int, n_issues: int = 40):
    """Return ``(issues, changes, comments, labels)`` for one simulated project."""
    past, future = random.Random(seed), random.Random(future_seed * 7919 + seed)

    def rng(t: datetime) -> random.Random:
        return past if t <= cut else future

    # Version release dates: the past fixes those released by `cut`; the future may move the
    # rest (but never to a date before `cut`, which would rewrite the past).
    release = {}
    for v in VERSIONS:
        d = T0 + timedelta(days=past.randint(10, 400))
        if d + timedelta(days=1) > cut:
            d = cut + timedelta(days=future.randint(1, 200))
        release[v] = d.replace(hour=0, minute=0, second=0, microsecond=0)

    issues, changes, comments = [], [], []
    for n in range(n_issues + 30):  # the last 30 issues may be created after the cut
        created = T0 + timedelta(hours=past.randint(0, 24 * 300))
        if n >= n_issues:
            created = cut + timedelta(hours=future.randint(1, 24 * 200))
        r0 = rng(created)
        iid = f"S:{n}"
        state = {
            "issuetype": r0.choice(TYPES),
            "priority": r0.choice(PRIORITIES),
            "assignee": r0.choice(PEOPLE + [None]),
            "reporter": r0.choice(PEOPLE),
            "timeoriginalestimate": r0.choice([None, "3600", "28800"]),
            "summary": r0.randint(5, 80),
            "description": r0.randint(0, 900),
            "Component": set(r0.sample(COMPONENTS, r0.randint(0, 2))),
            "labels": set(r0.sample(LABEL_WORDS, r0.randint(0, 2))),
            "Version": set(r0.sample(VERSIONS, r0.randint(0, 1))),
            "Fix Version": set(r0.sample(VERSIONS, r0.randint(0, 1))),
            "status": "Open",
            "resolution": None,
        }
        creator = state["reporter"]
        t = created
        hist = 0
        for _ in range(r0.randint(0, 12)):
            t = t + timedelta(hours=rng(t).randint(1, 24 * 30))
            r = rng(t)
            fld = r.choice(list(state) + ["Link", "Workflow"])
            hist += 1
            base = {"issue_id": iid, "project": "S", "at": t, "history_id": str(hist), "seq": 0,
                    "author_id": r.choice(PEOPLE), "field": fld, "field_type": "jira",
                    "from": None, "to": None, "from_string": None, "to_string": None,
                    "from_length": None, "to_length": None}  # fmt: skip
            if fld in ("issuetype", "priority", "status"):
                pool = {"issuetype": TYPES, "priority": PRIORITIES, "status": STATUSES}[fld]
                new = r.choice(pool)
                changes.append({**base, "from_string": state[fld], "to_string": new,
                                "from": state[fld], "to": new})  # fmt: skip
                state[fld] = new
            elif fld in ("assignee", "reporter"):
                new = r.choice(PEOPLE + ([None] if fld == "assignee" else []))
                old = state[fld]
                changes.append({**base, "from": _key(old) if old else None,
                                "to": _key(new) if new else None})  # fmt: skip
                state[fld] = new
            elif fld == "timeoriginalestimate":
                new = r.choice([None, "7200", "57600"])
                changes.append({**base, "from": state[fld], "to": new})
                state[fld] = new
            elif fld in ("summary", "description"):
                new = r.randint(0, 900)
                changes.append({**base, "from_length": state[fld], "to_length": new})
                state[fld] = new
            elif fld in ("Component", "Version", "Fix Version"):
                pool = COMPONENTS if fld == "Component" else VERSIONS
                item = r.choice(pool)
                if item in state[fld]:
                    state[fld].discard(item)
                    key = "from_string" if fld == "Component" else "from"
                    changes.append({**base, key: item, "from": item})
                else:
                    state[fld].add(item)
                    key = "to_string" if fld == "Component" else "to"
                    changes.append({**base, key: item, "to": item})
            elif fld == "labels":
                new = set(r.sample(LABEL_WORDS, r.randint(0, 3)))
                changes.append({**base, "from": " ".join(sorted(state[fld])),
                                "to": " ".join(sorted(new))})  # fmt: skip
                state[fld] = new
            elif fld == "resolution":
                new = None if state[fld] else r.choice(["Done", "Fixed", "Duplicate"])
                changes.append({**base, "from": state[fld], "to": new,
                                "from_string": state[fld], "to_string": new})  # fmt: skip
                state[fld] = new
                if new:
                    state["resolved_at"] = t
            elif fld == "Link":
                changes.append({**base, "to": f"S-{r.randint(0, 99)}"})
            else:
                changes.append(base)
            if r.random() < 0.4:
                comments.append({"issue_id": iid, "project": "S", "comment_id": f"{iid}c{hist}",
                                 "created": t, "updated": None, "author_id": r.choice(PEOPLE),
                                 "body_length": r.randint(1, 500)})  # fmt: skip
        issues.append({
            "issue_id": iid, "project": "S", "created": created,
            "resolved": state.get("resolved_at") if state["resolution"] else None,
            "resolution": state["resolution"], "issue_type": state["issuetype"],
            "priority": state["priority"], "assignee_id": state["assignee"],
            "reporter_id": state["reporter"], "creator_id": creator,
            "time_original_estimate_s": int(state["timeoriginalestimate"])
            if state["timeoriginalestimate"] else None,
            "summary_length": state["summary"], "description_length": state["description"],
            "components": sorted(state["Component"]), "labels": sorted(state["labels"]),
            "affects_version_ids": sorted(state["Version"]),
            "fix_version_ids": sorted(state["Fix Version"]),
        })  # fmt: skip

    labels = []
    for i in issues:
        fv = [c for c in changes if c["issue_id"] == i["issue_id"] and c["field"] == "Fix Version"]
        out = label_issue(i, fv, release)
        if isinstance(out, Label):
            labels.append(out.to_record())
    return issues, changes, comments, labels
