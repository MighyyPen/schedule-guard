# CLAUDE.md — Schedule Guard

Guidance for Claude (and any developer) working in this repository. Read this before writing any code.

## 1. What this project is

Schedule Guard is the research artefact for a UWS MSc (IT with Project Management, Group 11) dissertation. It predicts whether a Jira issue will be **late** and explains each prediction with SHAP, shown in a read-only Streamlit prototype.

- **Main research question:** How can explainable AI improve the transparency and practical usefulness of schedule-slippage predictions from issue-tracker data?
- **RQ1** prediction accuracy · **RQ2** most influential features · **RQ3** how XAI identifies/communicates factors · **RQ4** whether explanations improve understanding.
- It is a **research prototype**, not a production product. Correctness, honesty and reproducibility matter more than features or polish.
- Source documents (authoritative, in priority order):
  1. *Schedule Guard: Developer Meeting Brief* — https://claude.ai/artifact/L3HUMnARL5FiSyt53WN8WR
  2. `Schedule_Guard_MSc_Project_Specification.pdf` (this folder)
  If code and these documents disagree, follow the brief and flag the conflict — do not silently diverge.

## 2. Pipeline (end to end)

```
Public Jira Dataset (TAWOS fallback)
  → import into MongoDB → clean + exclusion report
  → late label (tolerances 0, 1, 7 days)
  → ≥20 features at each prediction snapshot (no leakage)
  → models: XGBoost vs logistic regression, random forest, prevalence baseline
  → TreeSHAP values + rule-based text explanation
  → stored predictions + explanations (keyed by issue_id + model_version)
  → Streamlit: risk list · issue explanation · global feature importance
```

One command must run everything from raw import to stored predictions and explanations (see §6).

## 3. Tech stack (fixed — do not substitute without asking)

| Area | Tool |
|---|---|
| Language | Python 3.11+ |
| Data | Public Jira Dataset (TAWOS fallback), MongoDB (local, or UK/EU Atlas), PyMongo, pandas |
| Modelling | XGBoost; scikit-learn for logistic regression, random forest, prevalence baseline; time-ordered CV |
| Calibration / stats | scikit-learn calibration; bootstrap confidence intervals |
| Explanation | `shap` (TreeSHAP) + fixed rule-based text template |
| Prototype | Streamlit, read-only |
| Testing | pytest, Playwright + axe-core |
| CI | GitHub Actions on the shared group repository |
| Config / secrets | environment variables via `.env` (never committed) |

No Node/React/Next.js, no Mongoose, no extra web framework. This project is Python-only.

## 4. Repository layout (target)

```
schedule-guard/
├── CLAUDE.md
├── README.md                 # reproduce-on-a-clean-machine instructions
├── pyproject.toml            # deps pinned; single source of truth
├── .env.example              # every required variable, no real values
├── Makefile                  # `make reproduce`, `make test`, `make app`
├── src/schedule_guard/
│   ├── config.py             # reads env vars, paths; fixed seed + tolerances
│   ├── db/                   # Mongo client, collections, JSON Schema validators, indexes
│   ├── ingest/               # dataset import + project feasibility checks
│   ├── clean/                # cleaning + exclusion report
│   ├── labels/               # late-label definition (0/1/7-day tolerances)
│   ├── features/             # snapshot feature builders (one module per feature group)
│   ├── models/               # training, time-ordered folds, tuning, calibration
│   ├── explain/              # TreeSHAP, additivity check, text template, recompute fn
│   ├── evaluate/             # metrics, bootstrap CIs, sensitivity analyses
│   └── pipeline.py           # single entry point: import → stored outputs
├── app/                      # Streamlit (3 views + limitations notice on every page)
├── tests/
│   ├── unit/
│   ├── leakage/              # automated no-leakage tests
│   ├── explain/              # additivity + traceability tests
│   ├── app/                  # Playwright, axe-core, displayed-vs-stored checks
│   └── perf/                 # p95 response at 1k / 10k / 100k issues
├── docs/
│   ├── label_spec.md
│   ├── data_model.md         # collections, fields, types, indexes
│   ├── feature_catalogue.md  # each feature → definition → snapshot rule → literature
│   ├── evaluation_protocol.md
│   ├── decisions/            # short ADRs for every non-obvious choice
│   └── architecture/         # diagrams
├── data/                     # gitignored (raw + interim); never commit dataset files
└── reports/                  # generated tables/figures for the dissertation
```

## 5. Non-negotiable research rules

These protect the validity of the dissertation. Breaking one invalidates results.

1. **No leakage.** Every feature uses only information available at the issue's prediction snapshot time. Each feature builder takes `snapshot_time` explicitly and must filter history to `<= snapshot_time`. Every new feature needs a leakage test in `tests/leakage/`.
2. **Time-ordered splits only.** No random train/test splits, no shuffled K-fold. Tune on time-ordered folds; the latest period is the held-out test set.
3. **The test period is untouched** until final evaluation. Never tune, select features or choose thresholds on it.
4. **Evaluation protocol is fixed before results** (`docs/evaluation_protocol.md`). Do not change metrics or decision rules after seeing results; if a change is unavoidable, record it as an ADR with the reason.
5. **Report misses honestly.** A missed target is analysed, not hidden or tuned away.
6. **Correlation, not causation.** In code comments, UI text and generated explanations, features "contributed to the prediction" — never "caused the delay".
7. **Explanations must be faithful.** Base value + SHAP values must equal model output (additivity test). Every text statement must trace to a specific SHAP value — no free-text or LLM-generated explanations.
8. **Reproducibility.** Fixed random seeds in `config.py`, pinned dependencies, and versioned outputs keyed by `issue_id` + `model_version`.

## 6. Commands

Keep these working at all times (update this section if they change):

```bash
make setup        # create env, install pinned deps (exact set from requirements.lock)
make lock         # regenerate requirements.lock after changing a pin in pyproject.toml
make data         # download the Public Jira Dataset (5.8 GB, resumable, MD5-checked) to data/raw/
make feasibility  # stage 1 report → reports/stage1_feasibility/
make db-start     # start the project-only MongoDB (127.0.0.1:27018, auth on); db-stop to stop
make db-init      # once per machine: create DB users, write credentials to .env
make reproduce    # full pipeline: import → clean → label → features → train → explain → store
make test         # pytest (unit, leakage, explain, integration — integration needs MONGO_TEST_URI)
make test-app     # Playwright + axe-core browser tests (starts the app itself; needs MONGO_TEST_URI)
make test-perf    # p95 response time at 1k/10k/100k issues → reports/stage7_app/ (slow)
make db-app-user  # once per machine: create the app's read-only DB user (MONGO_APP_URI)
make app          # streamlit run app/main.py
```

## 7. Data and storage rules

- MongoDB collections are validated with **JSON Schema** and have explicit indexes; document both in `docs/data_model.md`.
- Predictions and explanations share one agreed field contract (names + types). Mock data used before the final model exists must match this contract exactly, so the app needs no changes when real outputs arrive.
- Every cleaning step that drops records adds a reason to the **exclusion report**; the exclusion rate is a reported result.
- Atlas free tier is 512 MB — if it is too small, fall back to local MongoDB.
- Dataset licence and project selection rationale go in `docs/decisions/`.

## 8. Prototype rules (Streamlit)

- **Read-only.** No writes to the database from the app.
- Exactly three views: **risk list**, **issue explanation**, **global feature importance**.
- A **limitations notice on every page** (model is predictive not causal; SHAP limits; dataset scope).
- Show **anonymised issue identifiers** and aggregated features only.
- Displayed values must equal stored values (tested automatically; 30 also checked by hand).
- Targets: **p95 response ≤ 2 s** at 1,000 / 10,000 / 100,000 issues (30 runs each); **WCAG 2.2 AA** with no critical axe-core failures, keyboard-only usable, screen-reader friendly.
- Once all views pass their tests, the prototype is **frozen**: after that, fixes only.

## 9. Evaluation targets

| Area | Measure |
|---|---|
| Data | Exclusion rate reported; automated leakage tests pass |
| Models | Precision, recall, F1, AUC-PR, MCC, ROC-AUC on the latest test period, bootstrap CIs; calibrated probabilities |
| Explanations | Additivity test passes; every statement traces to a SHAP value |
| Prototype | Displayed = stored |
| Responsiveness | p95 ≤ 2 s at 1k/10k/100k issues |
| Accessibility | WCAG 2.2 AA, no critical failures |
| Reproducibility | One command rebuilds results on a clean machine (checked before hand-over) |

## 10. Delivery order (no fixed dates)

**Settled 2026-10-20:** the weekly dates in the meeting brief are **not** followed. Goal: finish the
whole system **as fast as possible**. Work the stages in this order — each one starts as soon as the
previous one's "done when" is met. Do not wait for calendar weeks.

| # | Stage | Done when |
|---|---|---|
| 1 | Data feasibility: deadline coverage, class balance, licence per project | ≥3 Jira projects chosen, or switch to TAWOS (ADR written) |
| 2 | Import into local MongoDB, clean, JSON Schema, exclusion report | Clean data in Mongo + exclusion report |
| 3 | Late label (0/1/7-day tolerances) | `docs/label_spec.md` + `docs/data_model.md` + label tests |
| 4 | ≥20 snapshot features, each with a leakage test; quick default-parameter model | Feature set + interim model results |
| 5 | Tuned XGBoost + logistic regression, random forest, prevalence baseline on time-ordered folds | `make reproduce` runs import → stored predictions |
| 6 | TreeSHAP, additivity test, text template, stored explanations, recompute function | Explanation stored for every test-period prediction |
| 7 | Streamlit app (3 views), Playwright + axe-core, perf tests | All app tests pass → prototype frozen |
| 8 | Final results with CIs + calibration, sensitivity analyses, diagrams, README | Clean-machine rebuild passes; hand-over pack ready |

To move fast, stages may overlap where they don't depend on each other (e.g. build the app on mock
data that follows the field contract in §7 while models are still being tuned).

**Fallbacks:** <3 qualifying Jira projects → TAWOS · final model late → interim model + mock data · SHAP too slow → stratified sample across projects · Atlas too small → local DB · slow at 100k → report the size where it fails and why.

## 11. Security

- Credentials only in environment variables; `.env` is gitignored; keep `.env.example` current.
- Database access uses authentication and IP allow-listing.
- Never log or print connection strings or secrets.
- No personal data in the UI or reports — anonymised identifiers only. No human participants are involved in testing.

## 12. How Claude should work here

- **Ask before** changing the stack, the label definition, the split strategy, the metrics, or the field contract.
- **Write tests with the code**, not after — especially leakage, additivity and displayed-vs-stored tests.
- Prefer small, typed (`typing` + docstrings), pure functions; keep I/O (Mongo, files) at the edges so logic is testable without a database.
- Record every non-obvious decision as a short ADR in `docs/decisions/NNNN-title.md` (context, decision, consequences) — these feed the methodology and discussion chapters.
- Keep generated tables and figures in `reports/` with the script that made them, so every number in the dissertation can be regenerated.
- Commit messages: imperative, scoped (e.g. `features: add reopen_count with leakage test`).
- Never commit dataset files, model binaries over a few MB, or `.env`.
- **Claude documents everything it builds** (settled 2026-10-20): docstrings on every public
  function, an updated README and `docs/` page for each stage, an ADR for each non-obvious choice,
  and a short "what was built / how it was tested / limitations" note per stage in
  `docs/stage_notes/`. Write these so they can be lifted into the dissertation chapters.
- Work fast: no calendar waiting. Finish a stage, show test results, then move straight to the next.

## 13. Decisions (from the meeting brief)

- [x] **Module ownership** — Settled 2026-10-20: Blessing builds **all** modules.
- [x] **Dates** — Settled 2026-10-20: brief's weekly dates dropped; finish ASAP in the order in §10.
- [x] **Prediction/explanation field contract** — Settled 2026-10-22: approved as drafted in `docs/data_model.md` (ADR 0005), keyed by `issue_id` + `model_version` + `tolerance_days`; snapshot at commitment (`labels.deadline_set_at`); one model per tolerance; app shows calibrated risk, explains the raw score. Changes only by ADR.
- [x] **Database** — Settled 2026-10-20: **local MongoDB** for now. Atlas (UK/EU) only if needed later.
- [x] **Repository and CI** — Settled 2026-10-20: private repo `blessingsunday1995/Schedule_Guard` on GitHub; CI is GitHub Actions (`.github/workflows/ci.yml`, lint + pytest), first run passed. Group members still to be added as collaborators.
- [x] **Progress reporting** — Settled 2026-10-20: report to **Blessing only** (for now). Claude reports at the end of every stage — what was built, test results, anything that slipped or failed — and immediately if something blocks progress or a research rule (§5) is at risk.
- [x] **Documentation** — Settled 2026-10-20: Claude documents the code, tests and stages (see §12).

**Group inputs:** the MoSCoW requirements, feature catalogue, data-governance statement, ethics confirmation and evaluation protocol are still owed by the group (Qudus, Yusuf, Oluwayemi). **Do not block on them:** where one is missing when a stage needs it, Claude drafts it in `docs/`, marks it *draft — awaiting group review*, and carries on. The evaluation protocol must still be written and committed **before** any final model results are produced (§5.4).
