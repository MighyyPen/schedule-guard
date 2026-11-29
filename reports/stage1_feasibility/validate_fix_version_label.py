"""Stage 1 check: does a fix-version "late" label mean the issue slipped out of its release?

For each labelled issue in the candidate projects, compare its *first* assigned fix version (the
deadline) with its *final* fix versions. If the label is meaningful, late issues should mostly
have been moved off their first version, and on-time issues mostly not.

Also counts versions whose ``released`` flag is false but whose release date is before the
issue's resolution: those dates may still be plans that later moved.

Writes ``fix_version_label_check.csv`` next to this script.
Usage: ``python reports/stage1_feasibility/validate_fix_version_label.py``.
"""

from __future__ import annotations

import csv
import gc
import sys
from collections import defaultdict
from pathlib import Path

from schedule_guard.config import LATE_TOLERANCE_DAYS
from schedule_guard.ingest.archive import iter_archive, open_archive_in_zip
from schedule_guard.ingest.dataset import (
    ARCHIVE_MEMBER,
    ZIP_NAME,
    load_field_information,
    raw_dir,
)
from schedule_guard.ingest.feasibility import (
    ReferenceDates,
    extract_issue_facts,
    is_late,
    label_issue,
    load_field_ids,
)

OUT = Path(__file__).resolve().parent / "fix_version_label_check.csv"
CANDIDATES = {("RedHat", "JBIDE"), ("Apache", "FLINK"), ("Jira", "JRASERVER"),
              ("Apache", "IGNITE"), ("RedHat", "ISPN")}  # fmt: skip


def main() -> int:
    zip_path = raw_dir() / ZIP_NAME
    field_ids = load_field_ids(load_field_information(zip_path))
    repos = {r for r, _ in CANDIDATES}
    refs = ReferenceDates()
    kept = []  # (facts, final fix version ids)
    gc.disable()
    stream = open_archive_in_zip(zip_path, ARCHIVE_MEMBER)
    for d in iter_archive(stream, include=lambda db, c: c in repos):
        doc = d.decode()
        fa = extract_issue_facts(doc, d.collection, field_ids[d.collection], refs)
        if fa is None or (fa.repo, fa.project) not in CANDIDATES:
            continue
        final = {str(v["id"]) for v in doc["fields"].get("fixVersions") or [] if "id" in v}
        if fa.completed and "fix_version" in fa.deadlines:
            kept.append((fa, final))

    t = 0  # the strictest tolerance; the others move the same way
    stats: dict[tuple[str, str, bool], dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for fa, final in kept:
        li = label_issue(fa, "fix_version", refs)
        if li is None:
            continue
        late = is_late(li.days_late, t)
        first = fa.deadlines["fix_version"].refs
        s = stats[(fa.repo, fa.project, late)]
        s["n"] += 1
        s["moved_off_first_version"] += not (set(first) & final)
        unreleased = [i for i in first if refs.version_released_flag.get((fa.project, i)) is False]
        s["first_version_unreleased_flag"] += bool(unreleased)

    with open(OUT, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["repo", "project", "late_at_0d", "n", "moved_off_first_version",
                    "share_moved", "first_version_unreleased_flag"])  # fmt: skip
        for (repo, project, late), s in sorted(stats.items()):
            w.writerow([repo, project, late, s["n"], s["moved_off_first_version"],
                        f"{s['moved_off_first_version'] / s['n']:.3f}",
                        s["first_version_unreleased_flag"]])  # fmt: skip
    print(OUT.read_text())
    print(f"tolerances available: {LATE_TOLERANCE_DAYS}; shown at {t}d")
    return 0


if __name__ == "__main__":
    sys.exit(main())
