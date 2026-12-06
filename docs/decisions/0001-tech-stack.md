# 0001 — Technology stack

- **Status:** Accepted
- **Date:** 2026-10-20
- **Source:** CLAUDE.md §3; *Schedule Guard: Developer Meeting Brief*; project specification

## Context

Schedule Guard is an MSc research prototype that predicts whether a Jira issue will be late and
explains each prediction. The work is judged on validity (no leakage, time-ordered evaluation),
faithful explanations, reproducibility on a clean machine, and an accessible read-only prototype.
The team is small, the timeline is 15 weeks, and the explanation method (TreeSHAP) is fixed by the
research questions.

## Decision

| Area | Choice | Why |
|---|---|---|
| Language | Python 3.11+ | One language covers data, modelling, explanation and UI; every library below is Python-native. |
| Data store | MongoDB (local, or UK/EU Atlas) via PyMongo | Jira issues and change histories are nested documents; JSON Schema validators give a checkable data model. PyMongo directly, no ODM, keeps queries explicit. |
| Data handling | pandas | Standard for tabular feature engineering; fits snapshot-based feature builders. |
| Main model | XGBoost | Strong on tabular data and supported by exact, fast TreeSHAP. |
| Baselines | scikit-learn (logistic regression, random forest, prevalence baseline) | Required comparisons for RQ1; scikit-learn also provides calibration and time-ordered splitting. |
| Explanation | `shap` (TreeSHAP) + fixed rule-based text template | TreeSHAP is exact for tree models, so the additivity test (base + SHAP = output) is meaningful. A fixed template — not an LLM — keeps every sentence traceable to a SHAP value. |
| Prototype | Streamlit, read-only | Fastest route to three read-only views in Python, no separate front-end codebase. |
| Testing | pytest; Playwright + axe-core | pytest for logic, leakage and additivity tests; Playwright drives the app for displayed-vs-stored, keyboard and WCAG 2.2 AA (axe-core) checks. |
| Lint / format | ruff | One fast tool for lint and formatting, configured in `pyproject.toml`. |
| CI | GitHub Actions | Runs lint and tests on every push and PR on the shared group repository. |
| Config / secrets | Environment variables via `.env` + python-dotenv | Keeps credentials out of the repository; `.env.example` documents every variable. |

Dependencies are pinned in `pyproject.toml` (single source of truth).

## Alternatives not taken

- **Node/React/Next.js front end** — a second language and build chain for three read-only views;
  excluded by CLAUDE.md §3.
- **Mongoose / ODM layers** — not Python; an ODM would also hide the queries the leakage rules depend on.
- **PostgreSQL** — viable, but the source data is document-shaped and the brief specifies MongoDB.
- **LLM-generated explanations** — cannot guarantee every statement traces to a SHAP value (CLAUDE.md §5.7).

## Consequences

- Everyone works in one Python environment; `make setup` creates it.
- Streamlit's rerun model means performance (p95 ≤ 2 s at 100k issues) must be designed for with
  caching and indexed queries; if it fails at a given size we report that size and why.
- Atlas free tier (512 MB) may be too small; the fallback is local MongoDB, with no code change
  beyond `MONGO_URI`.
- Changing any part of this stack requires group agreement and a new ADR.

Maintained by Group 11
