# Stage 1 — Data feasibility

**Result:** the Public Jira Dataset supports the study. 59 projects across 10 organisations have
enough issues with a pre-set deadline (the release date of their first fix version) and a usable
late/on-time balance. Three were selected (approved 2026-10-22): **JBIDE** (RedHat), **FLINK** (Apache) and
**JRASERVER** (Atlassian), with 29,826 labelled issues out of 100,012. TAWOS is not needed.
The decision and its evidence are in [ADR 0003](../decisions/0003-dataset-and-project-selection.md).

## What was built

| Component | Purpose |
|---|---|
| `src/schedule_guard/ingest/archive.py` | Streams documents out of the gzipped `mongodump` archive without restoring it (the dataset expands to ~60 GB; 7.7 GB of disk is free). |
| `src/schedule_guard/ingest/dataset.py` | Pins the dataset (Zenodo URL, size, MD5), downloads it with resume after every failure, and loads per-repository field definitions. |
| `src/schedule_guard/ingest/feasibility.py` | Rebuilds each issue's **first** deadline from its changelog for four sources (due date, Target end, fix-version release, sprint end), keeps it only if it was set before resolution, and computes coverage, late rates and test-period counts per project. |
| `scripts/download_dataset.sh` | Shell download loop; each attempt resumes from the current file size. |
| `reports/stage1_feasibility/make_feasibility_report.py` | One pass over all 2,686,282 issues (4.5 min) → `project_feasibility.csv`, `repo_summary.csv`, `run_metadata.json`. |
| `reports/stage1_feasibility/validate_fix_version_label.py` | Checks that "late" means the issue slipped out of its planned release → `fix_version_label_check.csv`. |

Commands: `make data` (download + MD5 check), then `make feasibility`.

## How it was tested

- **Archive parsing:** a synthetic archive with interleaved collections, a gzip layer, a bad
  magic number and truncation (5 tests).
- **Deadline reconstruction and metrics:** hand-built issues for first-versus-final due dates,
  deadlines added later, fix-version add/remove history, release dates known only from other
  issues, sprint strings with commas in their names, non-completed resolutions, strict lateness
  at each tolerance, and the qualification criteria (21 tests).
- **Leakage:** a deadline, fix version or sprint assigned at or after resolution is never used,
  and neither is a fix version assigned after its own release (10 tests in `tests/leakage/`).
- **Download:** resuming from existing bytes, retrying without losing bytes, restarting cleanly
  when the server ignores the range request, and rejecting a bad checksum (4 tests).
- **Real data:** the downloaded zip's MD5 matches Zenodo's published value
  (`02f85309d966092ea130ca0797aea795`). The scan reads every one of the 2,686,282 documents,
  skipping none.

## Results

| Deadline source | Labelled issues | Qualifying projects |
|---|---:|---:|
| Fix-version release date | 508,180 | 59 (10 repos) |
| Sprint planned end date | 126,240 | 29 (11 repos) |
| Due date | 9,352 | 0 |
| Target end | 90 | 0 |

Open-source Jira projects rarely use due dates, so the due-date field cannot carry the study.
Late issues were moved off their first fix version in 71–96% of cases and on-time issues in
5–13%, which supports reading the label as "slipped out of its planned release".

## Limitations and things that went wrong

- **Selection bias:** only completed issues given a fix version before resolution are labelled
  (42–79% of completed issues in the chosen projects).
- **Final release dates only:** the dataset stores each version's release date as of the
  January 2022 crawl. That is fine for the label but rules it out as a feature (see ADR 0003).
- **Draft thresholds:** the qualification thresholds are drafts set in ADR 0003; no source
  document defines them.
- **Brief not read:** the meeting brief could not be opened from this account.
- **Lost download:** the first download lost 1.4 GB when `curl --retry` restarted from byte 0.
  It was replaced by a loop that resumes every attempt. The full download took 84 attempts.
- **Slow first scan:** a 2.7M-issue pass first ran ~28× slower than expected because Python's
  cyclic garbage collector kept rescanning the retained objects. The report pauses it during the
  pass.

Maintained by Group 11
