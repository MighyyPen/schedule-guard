# Review protocol: Schedule Guard literature review

Written 29/11/2026 from the project specification (Qudus Oba, B01828003) and the record of what was done. Where the review differs from the specification, Section 9 says so. Sections 5 to 8 are partly pending (full-text stage).

## 1. Aim and questions
Establish, through a systematic and repeatable review, what is known about predicting and explaining schedule slippage from issue-tracker data, how such predictions are validated, benchmarked and explained, and which issue-tracker features the evidence supports (supports RQ1, RQ2 and RQ4).

## 2. Sources and searches (run 29/11/2026)
| Source | S1 hits | S2 hits | Fields and filters |
|---|---|---|---|
| Scopus | 3,744 | 676 | Title, abstract, keywords; 2010-2026; subject area Computer Science (S1 had 6,733 before the subject filter; a first S2 attempt searched all fields, returned 28,089 and was discarded) |
| IEEE Xplore | 3,477 | 127 | Abstract field; 2010-2026 |
| ACM Digital Library | 900 | 454 | Abstract field; 2010-2026; ACM Full-Text Collection |
| arXiv (API) | 459 | 421 | Abstract field; 2010-01-01 to 2026-11-29; computer science categories |
Total 10,258 records.

S1: (schedule OR delay OR slippage OR overrun) AND (issue OR Jira OR "issue tracker") AND (predict OR prediction OR forecast OR "machine learning")
S2: (explainable OR explainability OR interpretable OR SHAP) AND "software engineering"

Snowballing (backward and forward, citation lists, not Google Scholar) from Choetkiertikul et al. (2017) and Montgomery, Luders and Maalej (2022): pending.

## 3. Eligibility
Include: published 2010-2026 (IC1); empirical study on issue-tracker or agile project data (IC2) or empirical evaluation of explainability in software engineering (IC3).
Exclude: not in English (EC1); not empirical (EC2); duplicate or superseded report (EC3).

## 4. Selection process
1. Exports merged; 2,196 duplicates (same DOI or normalised title) and 33 whole-proceedings records removed: 8,029 records.
2. Keyword filter (record kept only if title or abstract has a software term, an outcome or explainability term, and a modelling term; terms listed in `auto_excluded.csv` header rule): 6,857 excluded, all kept in an audit file; 1,172 records to screen.
3. Title and abstract screening in a spreadsheet: Screener 1 (Qudus Adeola Oba) screened all 1,172; Screener 2 (Olaitan Marvellous Oladeji) independently screened a random fifth (235 records, seed 42) without seeing Screener 1's decisions. Maybe counted as Include for agreement. Cohen's kappa 0.92 (230 of 235 agreed; target 0.6).
4. The 5 disagreements go to discussion and, if unresolved, a third member.
5. Full-text screening: planned (171 records shortlisted) but not carried out because of the submission deadline; it is recorded as further work. The same second-screener rule (random fifth, kappa) would apply at this stage.

## 5. Quality checklist (five items, 0/1 each)
Objectives clear; dataset described; time-aware validation; baselines and metrics; threats to validity. The checklist describes studies and does not exclude them.

## 6. Data extracted (Coding sheet)
Dataset, deadline or target definition, validation design, baselines, metrics, statistical testing, whether explanations were evaluated, features used, schedule- or delay-specific flag.

## 7. Evidence grading for the feature catalogue
Specification rule: strong = at least two independent teams, consistent direction, each study scoring at least 4 of 5, one with time-aware validation; moderate = one team, or inconsistent direction; weak = a single low-scoring study or a hypothesised feature.
Rule A (used for the plausibility test, fixed in evaluation protocol section 12): strong = 3 or more studies with 2 or more time-aware; moderate = 2 or more; weak = 1; none = 0. Rule A ignores direction and study quality because most studies do not report direction.

## 8. Target
At least 40 included studies, with the schedule- or delay-specific subset reported separately. A planning figure; any shortfall is stated. Not demonstrated: the full-text stage was not carried out, so there is no final included count. The gap statement rests on the 36 studies coded in detail.

## 9. Deviations from the specification
1. IEEE, ACM and arXiv were searched in the abstract field only, not title, abstract and keywords.
2. Scopus was limited to the Computer Science subject area.
3. A keyword filter removed 6,857 of 8,029 de-duplicated records before screening; they were not read by a second person.
4. Screening was done in spreadsheets, not a dedicated screening tool.
5. The plausibility test used Rule A, not the specification's grading rule (direction was coded for very few features). A sensitivity analysis under the specification rule is reported in evaluation protocol section 13.3.
6. Google Scholar was not used as a database, as the specification says. Some candidate studies were first found by general web search; they are included only if they pass the same criteria.
7. The pilot against key studies found 6 of 10 (missed: Choetkiertikul et al. 2018 and 2019, Montgomery et al. 2022, Perez-Piqueras et al. 2025). They entered through snowballing and are reported.
8. The protocol was written after the searches, not in week 2.
9. The full-text stage was not carried out (deadline); the ≥40 included-studies target is not demonstrated and the gap statement rests on the 36 coded studies.

## 10. Tools and AI assistance
Exports were merged, de-duplicated and keyword-filtered with a script written with the help of an AI assistant (Claude, Anthropic). The AI assistant also drafted the initial coding notes and the evidence table, which the reviewers checked and confirmed. Title and abstract decisions were made by the two human screeners. [Group to confirm this statement against the university's rules on AI use before submission.]

Maintained by Group 11
