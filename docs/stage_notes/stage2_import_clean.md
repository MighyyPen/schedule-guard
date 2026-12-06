# Stage 2 — Import, clean, schema and exclusion report

**Result:** the three selected projects are in the project MongoDB as validated, clean
collections: **100,010 issues**, 2,035,917 changelog items, 422,435 comments and 998 versions.
Cleaning dropped **2 records** (0.002%), both duplicate copies of the same JRASERVER issues. Every
stored changelog is complete. Most exclusions will come in stage 3, when the label's eligibility
rules are applied (ADR 0003: 29,826 labelled issues expected).

## What was built

| Component | Purpose |
|---|---|
| `scripts/mongo_local.sh`, `db/bootstrap.py` | Project-only `mongod` (127.0.0.1:27018, auth on, `data/mongo/`) and least-privilege users with random passwords written only to `.env` (ADR 0004). |
| `ingest/importer.py` | Streams the archive once and upserts the selected projects' raw issues into `raw_issues` (re-runs replace, never duplicate). Records duplicates and stops if free disk falls below 2 GB. |
| `clean/normalise.py` | Pure function: raw issue → `issues`, `issue_changes`, `comments` and `versions` records, with UTC dates, anonymised person ids and text stored only as lengths. |
| `clean/cleaner.py` | Rebuilds the clean collections from `raw_issues` and records exclusions. |
| `clean/exclusions.py` | The registry of exclusion reason codes and their meanings. |
| `clean/report.py` | Exclusion waterfall and data-quality flags, **read back from MongoDB**; checks that the waterfall's end count equals the stored issues. |
| `db/schemas.py` | A `$jsonSchema` validator (strict, error) and indexes for every collection. |
| `pipeline.py` | `make reproduce` → `import`, then `clean`; each run is recorded in `pipeline_runs`. |
| `docs/data_model.md` | Every collection, field, type and index. |

Run: `make db-init` (once) → `make reproduce`. Import took 196 s and cleaning 51 s. MongoDB uses
1.0 GB of disk, leaving 7.0 GB free.

## How it was tested

- **Unit tests (10):** `normalise_issue` on hand-built issues: ids, UTC conversion across
  offsets, anonymised people (never falling back to a name), final-state fields, text kept as
  lengths only, comment lengths, version release dates, the changelog completeness flag,
  history before creation, and each exclusion reason.
- **Integration tests (9)** against a real MongoDB: `ensure_collections` is idempotent,
  normalised records pass every validator, malformed documents are rejected (wrong types, a
  missing required field, an unknown field), the change-uniqueness index blocks duplicates, and
  dates round-trip as UTC. They also run in CI against a throwaway `mongo:8.2` service.
- **Checks on the real data:**
  - all 7 collections have a strict validator and every index is in place;
  - 30 random issues (seed 42) match their raw documents on key, created, resolved, fix
    versions, status, change count and comment count;
  - both duplicates are the same issue twice, and the copy with the later `updated` time was
    kept;
  - re-running `clean` reproduced both report files byte for byte, with identical collection
    counts.
- **Totals:** `make test`: 79 passed. CI green on commit `57a02d6`.

## Results

`reports/stage2_clean/exclusion_report.csv`:

| Project | In archive | Duplicates | Other drops | Clean issues |
|---|---:|---:|---:|---:|
| JBIDE | 27,295 | 0 | 0 | 27,295 |
| FLINK | 25,492 | 0 | 0 | 25,492 |
| JRASERVER | 47,225 | 2 | 0 | 47,223 |

`reports/stage2_clean/data_quality.csv` (kept, but flagged):

| Project | Unresolved | Sub-tasks | No fix version at crawl | Changelog incomplete |
|---|---:|---:|---:|---:|
| JBIDE | 4.6% | 14.6% | 4.6% | 0 |
| FLINK | 16.1% | 20.9% | 37.6% | 0 |
| JRASERVER | 18.1% | 0% | 75.3% | 0 |

## Limitations and things that went wrong

- **Duplicates in stage 1:** stage 1 counted the 2 duplicate JRASERVER records twice (47,225
  issues instead of 47,223). The effect on its rates is under 0.01%.
- **Versions:** `versions` holds only versions that an issue still referenced at crawl time. A
  version that was assigned and later removed everywhere has no known release date. Stage 1 had
  the same limit, and the label simply cannot use such a version.
- **Final-state fields:** fields such as status, fix versions and story points on `issues` are
  the state at crawl. Snapshot features must rebuild earlier state from `issue_changes` (see
  `docs/data_model.md`).
- **`--fork`:** MongoDB's `--fork` does not work on macOS, so the start script runs `mongod` in
  the background and waits for the port to accept connections.
- **CI fix 1:** CI first failed because a container health check marked MongoDB unhealthy
  before it had started.
- **CI fix 2:** it then failed because `mongo:8.0` refuses to start on the runners' Linux kernel
  (6.19+, SERVER-121912). CI now uses `mongo:8.2` and a ping loop that reports its last error.

Maintained by Group 11
