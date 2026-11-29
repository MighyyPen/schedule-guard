"""Stage 1: measure deadline coverage and late-class balance for every Jira project.

Streams the Public Jira Dataset archive once (no MongoDB restore needed) and writes, next to
this script:

- ``project_feasibility.csv`` — one row per (repo, project, deadline source) with ≥100 labels
- ``repo_summary.csv``        — issues, completed issues and labelled issues per repo and source
- ``run_metadata.json``       — dataset checksum, criteria, counts and runtime

Usage: ``python reports/stage1_feasibility/make_feasibility_report.py [--zip PATH]``
(or ``make feasibility``).
"""

from __future__ import annotations

import argparse
import csv
import gc
import json
import sys
import time
from collections import defaultdict
from dataclasses import asdict
from pathlib import Path

from schedule_guard.config import LATE_TOLERANCE_DAYS
from schedule_guard.ingest.archive import iter_archive, open_archive_in_zip
from schedule_guard.ingest.dataset import (
    ARCHIVE_MEMBER,
    ZIP_MD5,
    ZIP_NAME,
    ZIP_URL,
    load_field_information,
    md5sum,
    raw_dir,
)
from schedule_guard.ingest.feasibility import (
    DEADLINE_SOURCES,
    DEFAULT_CRITERIA,
    FeasibilityAccumulator,
    load_field_ids,
    qualifies,
)

OUT_DIR = Path(__file__).resolve().parent
MIN_ROWS_LABELLED = 100


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--zip", type=Path, default=raw_dir() / ZIP_NAME)
    ap.add_argument("--skip-md5", action="store_true", help="skip the 6 GB checksum")
    args = ap.parse_args(argv)

    t0 = time.time()
    md5 = None if args.skip_md5 else md5sum(args.zip)
    if md5 is not None and md5 != ZIP_MD5:
        print(f"checksum mismatch: {md5} != {ZIP_MD5}", file=sys.stderr)
        return 1

    acc = FeasibilityAccumulator(field_ids=load_field_ids(load_field_information(args.zip)))
    # The pass keeps ~10^6 small objects; cyclic GC rescans them all repeatedly and slowed the
    # pass ~28x in testing. Nothing here creates reference cycles, so pause it for the pass.
    gc.disable()
    n_docs: dict[str, int] = defaultdict(int)
    for i, d in enumerate(iter_archive(open_archive_in_zip(args.zip, ARCHIVE_MEMBER)), 1):
        acc.add(d.decode(), d.collection)
        n_docs[d.collection] += 1
        if i % 100_000 == 0:
            print(f"{i:>9,} docs  {time.time() - t0:7.0f}s  kept={len(acc.kept):,}", flush=True)

    rows = acc.finish(DEADLINE_SOURCES, LATE_TOLERANCE_DAYS)

    tol = list(LATE_TOLERANCE_DAYS)
    with open(OUT_DIR / "project_feasibility.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            ["repo", "project", "source", "n_issues", "n_completed", "n_labelled", "coverage"]
            + [f"late_rate_{t}d" for t in tol]
            + ["first_created", "last_created", "span_years", "test_n"]
            + [f"test_late_{t}d" for t in tol]
            + ["qualifies", "fails"]
        )
        for p in rows:
            if p.n_labelled < MIN_ROWS_LABELLED:
                continue
            fails = qualifies(p, DEFAULT_CRITERIA)
            w.writerow(
                [p.repo, p.project, p.source, p.n_issues, p.n_completed, p.n_labelled]
                + [f"{p.coverage:.4f}"]
                + [f"{p.late_rate[t]:.4f}" for t in tol]
                + [p.first_created, p.last_created, f"{p.span_years:.2f}", p.test_n]
                + [p.test_late[t] for t in tol]
                + [not fails, ";".join(fails)]
            )

    repo_issues: dict[str, int] = defaultdict(int)
    repo_completed: dict[str, int] = defaultdict(int)
    for (repo, _), n in acc.n_issues.items():
        repo_issues[repo] += n
    for (repo, _), n in acc.n_completed.items():
        repo_completed[repo] += n
    repo_labelled: dict[tuple[str, str], int] = defaultdict(int)
    for p in rows:
        repo_labelled[(p.repo, p.source)] += p.n_labelled
    with open(OUT_DIR / "repo_summary.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            ["repo", "n_issues", "n_completed"] + [f"labelled_{s}" for s in DEADLINE_SOURCES]
        )
        for repo in sorted(repo_issues, key=lambda r: -repo_issues[r]):
            w.writerow(
                [repo, repo_issues[repo], repo_completed[repo]]
                + [repo_labelled[(repo, s)] for s in DEADLINE_SOURCES]
            )

    meta = {
        "dataset_url": ZIP_URL,
        "dataset_md5": md5 or "skipped",
        "archive_member": ARCHIVE_MEMBER,
        "tolerances_days": tol,
        "deadline_sources": list(DEADLINE_SOURCES),
        "criteria": asdict(DEFAULT_CRITERIA),
        "docs_per_repo": dict(sorted(n_docs.items())),
        "docs_total": sum(n_docs.values()),
        "docs_skipped_no_project_or_created": acc.n_skipped,
        "rows_written_min_labelled": MIN_ROWS_LABELLED,
        "qualifying_rows": sum(1 for p in rows if not qualifies(p, DEFAULT_CRITERIA)),
        "runtime_seconds": round(time.time() - t0),
    }
    (OUT_DIR / "run_metadata.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(meta, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
