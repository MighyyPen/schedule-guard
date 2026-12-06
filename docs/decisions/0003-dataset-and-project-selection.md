# 0003 — Dataset, deadline source and project selection

- **Status:** Accepted — approved by Olayemi on 2026-10-22 (deadline source, the three
  projects and the qualification thresholds)
- **Date:** 2026-10-22
- **Evidence:** `reports/stage1_feasibility/` (scripts + generated tables)

## Context

Schedule Guard predicts whether a Jira issue will be *late*, so every labelled issue needs a
deadline that was known **before** it was resolved. CLAUDE.md names the Public Jira Dataset with
TAWOS as the fallback if fewer than three projects qualify.

The Public Jira Dataset ([Montgomery, Lüders & Maalej, MSR 2022](https://arxiv.org/abs/2201.08368);
[Zenodo 15719919](https://zenodo.org/records/15719919), v7, 2025-06-23) holds 2,686,282 issues
from 16 public Jira repositories as one 5.8 GB `mongodump` archive. Restored, it needs ~60 GB;
the development machine has 7.7 GB free, so it is streamed instead of restored.

Jira offers four candidate deadlines. For each, the stage 1 scan took the **first** value an
issue was given (reconstructed from its changelog) and kept it only if it was set before
resolution — and, for versions and sprints, before that version's release or sprint's end.

## Evidence

Labelled = completed issues with a usable deadline. A (project, source) *qualifies* if it has
≥1,000 labelled issues, a minority class ≥10% at every tolerance, ≥2 years of data, and ≥30
minority-class issues in the latest 20% (the future test period) at every tolerance.

| Deadline source | Labelled issues (all repos) | Qualifying projects | Repos with one |
|---|---:|---:|---:|
| Fix-version release date | 508,180 | 59 | 10 |
| Sprint planned end date | 126,240 | 29 | 11 |
| Due date | 9,352 | 0 | 0 |
| Target end (Advanced Roadmaps) | 90 | 0 | 0 |

**Label validity check** (`validate_fix_version_label.py`, 0-day tolerance): if "late" means the
issue slipped out of its planned release, late issues should mostly have been moved off their
first fix version and on-time issues mostly not.

| Project | Late: moved off first version | On time: moved off first version |
|---|---:|---:|
| JBIDE | 85.2% | 11.7% |
| FLINK | 76.3% | 4.8% |
| JRASERVER | 71.0% | 11.6% |
| IGNITE (reserve) | 95.9% | 12.9% |
| ISPN (reserve) | 78.8% | 13.2% |

## Decision

1. **Dataset:** the Public Jira Dataset. TAWOS is not needed: 59 projects qualify.
2. **Deadline:** the release date of the **first fix version assigned** to the issue (earliest,
   if several were assigned at once). An issue is *late at tolerance t* if it was resolved more
   than *t* days after the end of that release day, for t ∈ {0, 1, 7}. The full label
   specification is written in stage 3 (`docs/label_spec.md`).
3. **Projects:** one per organisation, from fix-version projects with coverage ≥40% and data
   running into 2021, taking the largest in each organisation:

| Project | Repo | Issues | Completed | Labelled | Coverage | Late 0 d / 1 d / 7 d | Created range |
|---|---|---:|---:|---:|---:|---|---|
| JBIDE | RedHat | 27,295 | 20,071 | 15,946 | 79.5% | 19.1% / 18.2% / 16.2% | 2004-12 → 2021-12 |
| FLINK | Apache | 25,492 | 16,352 | 8,115 | 49.6% | 12.2% / 11.8% / 10.9% | 2014-06 → 2021-12 |
| JRASERVER | Jira (Atlassian) | 47,225 | 13,757 | 5,765 | 41.9% | 17.9% / 16.3% / 14.0% | 2002-02 → 2021-11 |
| **Total** | | **100,012** | **50,180** | **29,826** | | | |

   Reserves, if a project fails in stage 2: IGNITE (Apache, 7,304 labelled) and ISPN (RedHat,
   6,446 labelled).

## Why

- **Fix version over sprint:** about four times as many labelled issues, qualifies in nearly
  as many organisations, and matches the specification's framing of slippage against a release
  (§8.3). Sprint end dates remain a candidate for a sensitivity analysis.
- **One project per organisation:** results that hold across RedHat, Apache and Atlassian are
  less likely to be quirks of one Jira installation's workflow.
- **Coverage ≥40%:** a project where only a small share of completed issues have a pre-set fix
  version (e.g. QTBUG 20%, MongoDB SERVER 17%) would label an unrepresentative subset.

## Consequences

- **Features must not use the version's release date.** The dataset stores each version's
  *final* release date (as of the January 2022 crawl), which may have been moved after an
  issue's snapshot. Using it as a feature (e.g. "days until release") would leak future
  information. Using it as the **label's** deadline is fine: labels may use the outcome.
- **What "late" means:** "resolved after the release it was first planned for shipped", which
  in 71–96% of late cases coincides with the issue being moved to a later version.
- **Selection bias:** only issues given a fix version before resolution are labelled (42–79% of
  completed issues). Results generalise to planned work, not to all issues; this is reported.
- **Class balance:** 11–19% late at 0 days, so models need class weighting or threshold tuning
  on validation folds, and AUC-PR and MCC matter more than accuracy.
- **Scale:** the three projects hold 100,012 issues, which covers the 100,000-issue
  responsiveness test with real data.
- **Licence:** data CC BY 4.0, which permits use with attribution: cite Montgomery et al. (2022)
  in the dissertation and README. Personal data in the dataset is already replaced with UUIDs.
- **Disk:** stage 2 imports only these three projects (~100k issues), not the ~60 GB dataset.

## Notes

- The qualification thresholds (1,000 / 10% / 2 years / 30) were drafted here, as no source
  document sets them, and approved with this ADR.
- The meeting brief (authoritative source 1) could not be opened from this account, so this
  decision is checked against CLAUDE.md and the project specification only.

Maintained by Group 11
