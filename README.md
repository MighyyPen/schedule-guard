# Schedule Guard

Research prototype for a UWS MSc dissertation (IT with Project Management, Group 11). It predicts
whether a Jira issue will be **late** and explains each prediction with SHAP, shown in a read-only
Streamlit app. Predictions are correlational, not causal.

See [`CLAUDE.md`](CLAUDE.md) for the pipeline, research rules and repository layout, and
[`docs/decisions/`](docs/decisions/) for design decisions.

> **Status:** all 8 stages done. The test period was evaluated once
> ([results](docs/stage_notes/stage8_final.md)). Stage notes are in
> [`docs/stage_notes/`](docs/stage_notes/) and decisions in [`docs/decisions/`](docs/decisions/).

## Results in brief

On the held-out test period (5,974 issues committed from 2019-07-12), XGBoost predicts lateness
better than chance at every tolerance: AUC-PR 0.226 [95% CI 0.203–0.254] at 0 days against a
base rate of 0.128. It does not significantly beat logistic regression. The signal is clear for
JBIDE, modest for FLINK and absent for JRASERVER. Every prediction in the test period has a
faithful TreeSHAP explanation, shown in a read-only, accessible prototype. Full results,
threats to validity and research-question answers: [stage 8 note](docs/stage_notes/stage8_final.md).
Architecture: [`docs/architecture/pipeline.md`](docs/architecture/pipeline.md).
A clean rebuild from a fresh clone reproduced every stored output
([check](reports/stage8_final/rebuild_check.txt)).

## Hand-over map

| Need | Where |
|---|---|
| Research results (RQ1–RQ3), sensitivity analyses, threats to validity | `docs/stage_notes/stage8_final.md`, `reports/stage8_final/` |
| Label definition and eligibility | `docs/label_spec.md` |
| Features (36), with availability rules | `docs/feature_catalogue.md` (draft; literature column for the group) |
| Evaluation protocol (and its dated change log) | `docs/evaluation_protocol.md` (draft for group review) |
| Every collection and field | `docs/data_model.md` |
| Why each non-obvious choice was made | `docs/decisions/0001`–`0007` |
| What was built, tested and went wrong, per stage | `docs/stage_notes/` |
| Manual check of 30 issues still to do | `reports/stage7_app/hand_check_list.csv` |
| Hosted copy of the app on Railway (private, read-only) | `docs/deploy_railway.md`, ADR 0008 |

## Prerequisites

- **Python 3.11 or newer** (`python3.11 --version`)
  - macOS: `brew install python@3.11`
  - Ubuntu/Debian: `sudo apt install python3.11 python3.11-venv`
  - Windows: install from python.org and use WSL or Git Bash for `make`
- **make** and **git**
- **MongoDB 8.2** server binaries (`mongod`), e.g. `brew tap mongodb/brew && brew install
  mongodb-community` on macOS. Nothing needs to be running: `make db-init` starts a separate,
  project-only instance (ADR 0004). MongoDB 8.0 does not start on Linux kernels 6.19+.
- **~10 GB free disk:** 5.8 GB for the dataset zip plus ~1 GB for the database.

## Set up on a clean machine

```bash
git clone <shared-repo-url> schedule-guard
cd schedule-guard

make setup                 # creates .venv and installs the exact locked dependency set
make data                  # downloads the dataset (5.8 GB) and checks its MD5
make db-init               # starts the project MongoDB and writes credentials to .env
make reproduce             # import → clean → label → features → train → explain (~1 h first time)
make db-app-user           # once: read-only database user for the app
make app                   # the prototype at http://localhost:8501
```

`make db-init` needs MongoDB installed (`brew install mongodb-community` on macOS) but not
running: it starts its own instance on `127.0.0.1:27018` with authentication on, separate from
any system MongoDB. Credentials go only into `.env` (gitignored, mode 600).

If your Python 3.11+ binary has a different name, pass it: `make setup PYTHON=python3.12`.

Check everything works:

```bash
make lint
make test
```

Check the database is reachable:

```bash
.venv/bin/python -c "from schedule_guard.config import get_settings; \
from schedule_guard.db.client import get_client, ping; print(ping(get_client(get_settings())))"
```

## Commands

| Command | What it does |
|---|---|
| `make setup` | Create `.venv` and install `requirements.lock` exactly (incl. dev tools) |
| `make lock` | Re-resolve `requirements.lock` after changing a pin in `pyproject.toml` |
| `make lint` | `ruff check` and `ruff format --check` |
| `make format` | Apply ruff formatting and safe fixes |
| `make test` | pytest: unit, leakage, explanation and integration tests (integration needs `MONGO_TEST_URI`, else skipped) |
| `make test-app` | Playwright + axe-core browser tests; installs Chromium and starts the app itself |
| `make test-perf` | p95 response time at 1k/10k/100k issues → `reports/stage7_app/response_times.csv` (slow) |
| `make db-app-user` | Once per machine: create the app's read-only database user |
| `make app` | Run the read-only Streamlit prototype (needs `make db-app-user` once) |
| `make data` | Download the Public Jira Dataset (5.8 GB zip, resumable, MD5-checked) into `data/raw/` |
| `make feasibility` | Stage 1: deadline coverage + class balance per project → `reports/stage1_feasibility/` |
| `make db-start` / `make db-stop` | Start / stop the project MongoDB (`127.0.0.1:27018`, auth on) |
| `make db-init` | Once per machine: create the database users and write `.env` |
| `make reproduce` | Full pipeline: import → clean → label → features → train → explain; searches are cached in `data/interim/tuning/` |

## Dependencies

Direct dependencies are pinned in `pyproject.toml`; `requirements.lock` pins every transitive
dependency too, and is what `make setup` and CI install. To add or change a dependency, edit
`pyproject.toml`, run `make lock`, then `make test` (a test fails if the two disagree). See
[ADR 0002](docs/decisions/0002-dependency-lock-file.md).

## Configuration

All settings come from environment variables (or `.env`, which is gitignored). See
[`.env.example`](.env.example).

| Variable | Required | Default | Meaning |
|---|---|---|---|
| `MONGO_URI` | yes | — | MongoDB connection string (never logged) |
| `MONGO_DB_NAME` | yes | — | Database name |
| `MONGO_TEST_URI` | for `make test` | — | Integration-test user on `schedule_guard_test` (written by `make db-init`; tests skip without it) |
| `DATA_DIR` | no | `data` | Raw and interim data (gitignored) |

The random seed (`42`) and the late-label tolerances (0, 1 and 7 days) are fixed in
`src/schedule_guard/config.py` rather than configurable, so every run reproduces the same results
and uses the same label definition. Setting `RANDOM_SEED` or `LATE_TOLERANCE_DAYS` is an error.

## Data

The source is the **Public Jira Dataset** (Montgomery, Lüders & Maalej, MSR 2022;
[Zenodo record 15719919](https://zenodo.org/records/15719919), v7, 2025-06-23), licensed
CC BY 4.0. `make data` downloads it to `data/raw/` and verifies its MD5. Dataset files are never
committed (`data/` is gitignored).

Disk: the zip is 5.8 GB. A full `mongorestore` would need ~60 GB, so the project never restores
it whole: stage 1 streams the archive to measure every project, and stage 2 imports only the
selected projects. Allow ~10 GB free in total.

Maintained by Group 11
