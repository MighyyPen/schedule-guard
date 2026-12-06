# Stage 7 — Streamlit prototype

**Result:** a read-only Streamlit app with exactly three views (risk list, issue explanation,
global feature importance) and a limitations notice on every page. It passes all browser
tests:

- **Accessibility:** no serious or critical WCAG 2.2 A/AA violations (axe-core); keyboard-only
  use works.
- **Displayed = stored:** at every tolerance in the browser tests, and for 30 of 30 sampled real
  issues.
- **Responsiveness:** p95 ≤ 2 s for every view at 1,000, 10,000 and 100,000 issues.

## The three views

| View | URL | Shows |
|---|---|---|
| Risk list | `/` | Test-period issues ranked by calibrated risk, 50 per page, filterable by project; flagged when risk ≥ the model's threshold. |
| Issue explanation | `/issue?issue=<display_id>` | Risk, flag, commitment date, the 5 template statements, the top 10 contributions (all 36 on request), and base value + contributions = raw score. |
| Global feature importance | `/importance` | Mean absolute contribution per factor over the test period. |

The tolerance (0, 1 or 7 days) is chosen in the sidebar and kept in the URL. Only anonymised
`<project>-<10 hex>` ids are shown (ADR 0007), never Jira keys.

## How read-only and accessible are ensured

- **Read-only by construction:** the app connects as `sg_app`, which has MongoDB's `read`
  role only (`make db-app-user`). Insert, update, upsert, delete, drop and create are refused
  by the database (code 13; `tests/integration/test_app_user.py`). A test also checks that the
  app's code contains no write calls.
- **Accessible tables:** tables are semantic HTML (`<caption>`, `<th scope>`), built by
  `schedule_guard/app_view.py`. Streamlit's default data grid draws on a canvas, which screen
  readers cannot read.
- **Contrast fix:** Streamlit's `st.caption` grey (#83858c on white, 3.68:1) failed WCAG AA,
  so it is not used.
- **Prototype settings:** the developer toolbar is hidden and error details are off
  (`.streamlit/config.toml`).

## How it was tested

| Check | Where | Result |
|---|---|---|
| Each view loads, with the limitations notice | `tests/app` | pass (3 views) |
| Exactly three views in the navigation | `tests/app` | pass |
| Risk list = stored (every row, every tolerance) | `tests/app` | pass |
| Issue view = stored (risk, flag, date, every statement, top-10 table, raw score) | `tests/app` | pass |
| Importance table = stored (every tolerance) | `tests/app` | pass |
| Risk-list link opens the issue; unknown id shows a message | `tests/app` | pass |
| Keyboard only: Tab reaches an issue link, Enter opens it | `tests/app` | pass |
| Anonymised ids only (no Jira keys or internal ids) | `tests/app` | pass |
| axe-core 4.14.0, WCAG 2.2 A/AA: no serious/critical violations | `tests/app` | pass (3 views) |
| Read-only database user | `tests/integration` | pass (6 write kinds refused) |
| Real database, 30 sampled issues (seed 42), displayed = stored | `reports/stage7_app/check_real_app.py` | 30/30 |
| p95 response time, 30 runs per view per size | `tests/perf` → `reports/stage7_app/response_times.csv` | all ≤ 2 s |

Mock data for the browser tests is produced by the real pipeline code on a synthetic table,
so it follows the field contract exactly (CLAUDE.md §7). The response-time data is
contract-exact synthetic records at each size.

### Response time (seconds; target p95 ≤ 2 s)

| Issues | Risk list p95 (max) | Issue explanation p95 (max) | Global importance p95 (max) |
|---:|---:|---:|---:|
| 1,000 | 0.25 (0.33) | 0.35 (0.85) | 0.34 (1.38) |
| 10,000 | 0.24 (0.29) | 0.33 (0.34) | 0.33 (0.36) |
| 100,000 | 0.96 (1.98) | 0.34 (0.38) | 0.34 (0.35) |

## Still to do by hand

- **Hand check:** `reports/stage7_app/hand_check_list.csv` lists 30 sampled real issues with
  their URLs and stored values. CLAUDE.md §8 asks for 30 to be checked by a person: open each
  in the app (`make app`) and fill in `checked_by` and `matches`.

## Limitations and things that went wrong

- **Risk list at 100,000 issues:** p95 meets the target (0.96 s), but the slowest load
  (1.98 s) was close to the limit. Each load counts the matching predictions and lists the
  projects, which grows with the data. It is the first thing to cache if the data grows.
- **Measurement scope:** response time is measured on this machine (8 GB RAM, local MongoDB),
  from navigation until the view's table has rendered. It is not a production load test with
  concurrent users.
- **Automated accessibility only:** axe-core finds about a third to a half of WCAG issues
  automatically. A screen-reader walk-through (e.g. VoiceOver) has not been done.
- **Page-not-found bug:** the first version served the risk list at `/risk-list`. Streamlit
  always serves the default page at `/`, so a "Page not found" dialog appeared and blocked
  clicks. Fixed; the risk list is at `/`.
- **Display ids:** they were lengthened from 6 to 10 hex characters before the app was built
  (ADR 0007).

Maintained by Group 11
