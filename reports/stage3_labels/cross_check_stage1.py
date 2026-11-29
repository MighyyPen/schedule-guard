"""Stage 3 check: the stored labels equal stage 1's independent implementation, issue by issue.

Stage 1 (``ingest/feasibility.py``) labels raw archive documents; stage 3 (``labels/late.py``)
labels the clean collections. Re-running stage 1's logic on the stored raw documents must give
the same labelled issues and the same ``days_late`` for each. Writes ``cross_check_stage1.txt``.
Usage: ``python reports/stage3_labels/cross_check_stage1.py`` (needs the database running).
"""

from __future__ import annotations

import gc
import sys
from pathlib import Path

from schedule_guard.config import LATE_TOLERANCE_DAYS, SELECTED_PROJECTS, get_settings
from schedule_guard.db.client import get_client, get_database
from schedule_guard.ingest.dataset import ZIP_NAME, load_field_information, raw_dir
from schedule_guard.ingest.feasibility import (
    ReferenceDates,
    extract_issue_facts,
    label_issue,
    load_field_ids,
)

OUT = Path(__file__).resolve().parent / "cross_check_stage1.txt"


def main() -> int:
    settings = get_settings()
    db = get_database(get_client(settings), settings)
    fids = load_field_ids(load_field_information(raw_dir(settings.data_dir) / ZIP_NAME))
    gc.disable()
    refs, facts = ReferenceDates(), []
    for repo, project in SELECTED_PROJECTS:
        for r in db.raw_issues.find({"project": project}):
            facts.append((r["_id"], extract_issue_facts(r["doc"], repo, fids[repo], refs)))
    stage1 = {}
    for iid, fa in facts:
        li = label_issue(fa, "fix_version", refs)
        if li is not None:
            stage1[iid] = li.days_late
    stage3 = {d["_id"]: d["days_late"] for d in db.labels.find({}, {"days_late": 1})}
    both = set(stage1) & set(stage3)
    flips = sum((stage1[i] > t) != (stage3[i] > t) for i in both for t in LATE_TOLERANCE_DAYS)
    maxdiff = max((abs(stage1[i] - stage3[i]) for i in both), default=0.0)
    lines = [
        f"stage-1 logic labelled: {len(stage1)}",
        f"stage-3 stored labels:  {len(stage3)}",
        f"only in stage 1: {len(set(stage1) - set(stage3))}",
        f"only in stage 3: {len(set(stage3) - set(stage1))}",
        f"max |days_late| difference (days): {maxdiff:.9f}",
        f"late-flag disagreements over tolerances {list(LATE_TOLERANCE_DAYS)}: {flips}",
    ]
    OUT.write_text("\n".join(lines) + "\n")
    print(OUT.read_text())
    ok = stage1.keys() == stage3.keys() and flips == 0 and maxdiff < 1e-9
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
