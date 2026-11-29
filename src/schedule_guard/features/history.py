"""Reconstruct a field's value at an earlier time from the changelog (pure).

``issues`` holds each field's *final* value (January 2022). The value at snapshot time ``s`` is
recovered from ``issue_changes``. A change at exactly ``s`` counts as known at ``s``: the snapshot
is the instant just after the commitment edit, which may change several fields at once.

Jira records fields in three ways, each with its own reconstruction:

- **scalar** (type, priority, assignee, estimate, text lengths): each change has the old value
  (``from``) and new value (``to``).
- **delta set** (Component, Fix Version, affects Version, Link): each change adds (``to``) or
  removes (``from``) one item.
- **full set** (labels): each change has the whole old and new set, space-separated.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime
from typing import Any

_KEY = re.compile(r"<<\|author_key\|([0-9a-f-]{36})\|>>")


def person_id(raw: str | None) -> str | None:
    """Anonymised UUID from a changelog person value (``<<|author_key|<uuid>|>>``), or None."""
    if not raw:
        return None
    m = _KEY.search(raw)
    return m.group(1) if m else None


def _order(c: Mapping[str, Any]) -> tuple:
    hid = str(c.get("history_id") or "")
    return (c["at"], int(hid) if hid.isdigit() else -1, hid, c.get("seq", 0))


def sort_changes(changes: Iterable[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    """Chronological order; ties broken by numeric history id, then item position."""
    return sorted(changes, key=_order)


def scalar_at(
    changes: Sequence[Mapping[str, Any]], final: Any, s: datetime, key: str = "to"
) -> Any:
    """Value of a single-valued field at time ``s``.

    The ``to`` value of the last change at or before ``s``; if every change is after ``s``, the
    ``from`` value of the first one (the value at creation); with no changes, ``final``.
    ``key`` selects the value column (``to``/``to_string``/``to_length``); the matching
    ``from`` column is derived from it.
    """
    from_key = "from" + key[2:]
    ordered = sort_changes(changes)
    before = [c for c in ordered if c["at"] <= s]
    if before:
        return before[-1].get(key)
    if ordered:
        return ordered[0].get(from_key)
    return final


def delta_set_at(
    changes: Sequence[Mapping[str, Any]], final: Iterable[str], s: datetime, key: str = "to"
) -> set[str]:
    """Items of an add/remove field at time ``s``: the final set with later changes undone.

    ``key`` selects the value column (``to`` for ids, ``to_string`` for names); the matching
    ``from`` column is derived from it.
    """
    from_key = "from" + key[2:]
    state = {str(x) for x in final}
    for c in reversed(sort_changes(changes)):
        if c["at"] <= s:
            break
        if c.get(key):
            state.discard(str(c[key]))
        if c.get(from_key):
            state.add(str(c[from_key]))
    return state


def full_set_at(
    changes: Sequence[Mapping[str, Any]], final: Iterable[str], s: datetime
) -> set[str]:
    """Items of a whole-set field (labels, space-separated) at time ``s``."""
    return set((scalar_at(changes, " ".join(final), s) or "").split())


def intervals(
    changes: Sequence[Mapping[str, Any]],
    final: Iterable[str],
    created: datetime,
    *,
    delta: bool,
    value: str = "to",
) -> list[tuple[str, datetime, datetime | None]]:
    """``(item, start, end)`` periods during which each item was set (end None = still set).

    ``delta=True`` for add/remove fields (an item can come and go); ``False`` for scalar
    fields, where each change replaces the single value (``value`` selects the column).
    """
    ordered = sort_changes(changes)
    out: list[tuple[str, datetime, datetime | None]] = []
    if delta:
        state = {str(x) for x in final}
        for c in reversed(ordered):
            if c.get("to"):
                state.discard(str(c["to"]))
            if c.get("from"):
                state.add(str(c["from"]))
        open_: dict[str, datetime] = {x: created for x in state}
        for c in ordered:
            if c.get("from") and str(c["from"]) in open_:
                item = str(c["from"])
                out.append((item, open_.pop(item), c["at"]))
            if c.get("to") and str(c["to"]) not in open_:
                open_[str(c["to"])] = c["at"]
        out.extend((x, t, None) for x, t in open_.items())
        return out
    from_key = "from" + value[2:]
    current = ordered[0].get(from_key) if ordered else (next(iter(final), None))
    start = created
    for c in ordered:
        if current:
            out.append((str(current), start, c["at"]))
        current, start = c.get(value), c["at"]
    if current:
        out.append((str(current), start, None))
    return out
