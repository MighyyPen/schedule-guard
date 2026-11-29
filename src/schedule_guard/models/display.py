"""Anonymised issue identifiers shown in the app (CLAUDE.md §8; field contract ``display_id``).

``<project>-<10 hex>`` from a salted SHA-256 of ``issue_id`` (ADR 0007: 6 hex collided). The salt
is fixed in code, so the same issue always gets the same display id, and the Jira key and numeric
id are not shown.
"""

from __future__ import annotations

import hashlib

#: Fixed so display ids are stable across runs. It does not protect against someone who has the
#: source code; the aim is only that the app never shows Jira keys or ids.
DISPLAY_SALT = "schedule-guard-display-v1"

#: Hex characters in a display id (ADR 0007). 6 collided for 8 of 29,826 labelled issues, and 8
#: collides at the 100,000-issue scale of the response-time tests; 10 gives ~0.005 expected.
DISPLAY_HEX = 10


def display_id(issue_id: str, project: str) -> str:
    """The anonymised display id for one issue."""
    digest = hashlib.sha256(f"{DISPLAY_SALT}|{issue_id}".encode()).hexdigest()
    return f"{project}-{digest[:DISPLAY_HEX]}"
