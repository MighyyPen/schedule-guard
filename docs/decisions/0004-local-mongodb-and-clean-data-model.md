# 0004 — Project-only MongoDB instance and the clean data model

- **Status:** Accepted
- **Date:** 2026-10-22
- **Related:** CLAUDE.md §7, §11, §13 (local MongoDB settled 2026-10-22); ADR 0003

## Context

CLAUDE.md settles on local MongoDB and requires authenticated database access with IP
allow-listing (§11). The development Mac already runs a system MongoDB on port 27017 without
authentication, which other projects may use. The Public Jira Dataset cannot be restored in full
(~60 GB against ~9 GB free).

## Decision

1. **A separate, project-only `mongod`** (`scripts/mongo_local.sh`, `make db-start`): data in
   `data/mongo/` (gitignored), port 27018, bound to `127.0.0.1` only (the allow-list),
   `--auth` on, a 1 GB WiredTiger cache (the machine has 8 GB RAM). The system instance is
   left untouched.
2. **Least-privilege users** created by `make db-init` with random passwords written only to
   `.env` (mode 600): an admin user, a pipeline user limited to `schedule_guard`, and a test user
   limited to `schedule_guard_test`. A read-only app user follows in stage 7.
3. **Import only the selected projects**, streamed from the archive, into `raw_issues`
   (zstd-compressed). Cleaning then rebuilds the typed collections from `raw_issues`.
4. **Split final state from history.** `issues` holds the state at crawl; `issue_changes` holds
   every timestamped change; `comments` holds timing and length only. Snapshot features are built
   from history, which makes leakage checks possible (`at <= snapshot_time`).
5. **No free text in clean collections:** text fields become lengths. This keeps the clean data
   small and avoids storing text the study does not use.

## Consequences

- `make db-start` must run before the pipeline; `make reproduce` starts the database itself.
- On a clean machine `make db-init` runs once; it refuses to overwrite an existing `.env`.
- Re-running import or clean replaces the selected projects' data rather than duplicating it.
- Text-based features (e.g. keywords in descriptions) would need a change to the clean step and
  a new ADR.
- CI runs the integration tests against a throwaway `mongo:8.2` service container with CI-only
  credentials; no real data reaches CI.

Maintained by Group 11
