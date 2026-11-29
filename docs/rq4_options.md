# RQ4 — options for evaluating whether explanations improve understanding

> **Draft — awaiting group and supervisor decision.** Prepared for Group 11 (Harrison, Qudus, Marvel, Sayo and Oluwayemi), with drafting assistance from Claude (AI), on 2026-10-29. Nothing
> here has been run. No code, model, threshold, metric or field contract was changed to write it.
> The literature named in §4 is given from memory and **must be checked by the group before it is
> cited** (same rule as the feature catalogue: no citation is invented or assumed verified).

**RQ4:** *To what extent do explainable predictions improve users' understanding and
interpretation of schedule slippage risks?* (spec §4; objective 8).

**Current position:** RQ4 is **not evaluated** by the artefact (`docs/stage_notes/stage8_final.md`).
The spec (§8.5) plans "a small user evaluation [that] may compare participants' interpretation of
predictions with and without explanations". CLAUDE.md §11 says "No human participants are
involved in testing". The two cannot both hold, so the group and supervisor must choose one of:

| Option | Answers RQ4 as written? | Needs | Main risk |
|---|---|---|---|
| **(a)** Small user study under UWS ethics approval | Yes, with a small sample | Ethics approval, participants, ~2–3 weeks | Approval or recruitment does not arrive in time |
| **(b)** Analytical evaluation, no participants | Partly: explanation *quality*, not user *understanding* | Only stored outputs | RQ4 must be reworded or answered indirectly |
| (a) + (b) | Yes, and the quality evidence stands even if (a) falls through | Both | Most work |

**Suggestion (for discussion, not decided):** commit to (b) now, since it needs nothing new, and
run (a) only if ethics approval is granted. If (a) is chosen, CLAUDE.md §11 must be amended and an
ADR written first. The study is not "testing" of the software, but the rule as written covers it.

## 1. What the app shows (the material either option uses)

The prototype is frozen. Both options use its screens exactly as they are.

- **Risk list:** test-period issues, highest risk first. Columns: Issue (anonymised id), Project,
  Predicted risk (calibrated), Flagged as likely late (threshold 17.5% at 0 days), Committed on,
  Rank.
- **Issue explanation:** three figures (*Predicted risk of being late*, *Flagged as likely late*,
  *Committed to its release on*), then "Main factors": up to 5 template sentences, a
  contributions table, and the additivity line (base value + contributions = raw score).
- **Global feature importance:** mean |SHAP| per feature over the test period.
- **Limitations notice** on every page: predictions, not causes; log-odds scale; three projects.

A real stored explanation, as the app displays it (`JBIDE-876959185a`, 0 days, risk 20%,
flagged Yes):

> - Description length: 7811 characters. This contributed to a lower predicted risk of being late (-0.21 on the model's log-odds scale).
> - Open issues in the project: 1499. This contributed to a higher predicted risk of being late (+0.15 on the model's log-odds scale).
> - Assignee's past late share: unknown. This contributed to a higher predicted risk of being late (+0.13 on the model's log-odds scale).
> - Issue age at commitment: 0 days. This contributed to a lower predicted risk of being late (-0.08 on the model's log-odds scale).
> - Share of the release already resolved: 51%. This contributed to a lower predicted risk of being late (-0.07 on the model's log-odds scale).

## 2. Option (a) — small user study (draft protocol)

### 2.1 Before anything else

1. Supervisor agrees the design; the group applies for **UWS ethics approval**. No recruitment,
   piloting with outsiders, or data collection happens before written approval.
2. CLAUDE.md §11 is amended and an ADR records why.
3. This protocol (tasks, answer key, hypotheses, analysis) is committed **before** the first
   participant, mirroring research rule §5.4. Any later change is logged with its reason.

### 2.2 Design

- **Participants:** 12–20 adults with some project-management or software-team experience (e.g.
  MSc IT/PM students). Voluntary, informed consent, free to withdraw. No names or emails stored
  with responses; each participant gets a random code.
- **Conditions** (within-subjects, so each person is their own control):
  - **A — prediction only:** the risk, the flag and the commitment date. These are the three
    figures at the top of the issue page, shown as a screenshot cropped above "Main factors".
  - **B — prediction + explanation:** the full issue explanation page.
  - No app change is needed: condition A is a cropped screenshot of the frozen app.
- **Material:** 8 test-period issues per participant, 4 per condition. They are drawn by a fixed
  seed (42) and stratified by project (FLINK, JBIDE, JRASERVER) and flag (Yes/No). Two sets are
  swapped between conditions, and the condition order is counterbalanced (half A first, half B
  first). The issues are fixed in the committed protocol, before anyone takes part.
- **Session:** about 30 minutes, online or in person, screens only. Participants never see the
  live database.
- **Using test-period issues is safe for §5:** the study only reads stored predictions. It does
  not train, tune, select features or choose thresholds.

### 2.3 Tasks per issue (scored against stored values: an answer key exists)

| # | Task | Condition | Correct answer comes from |
|---|---|---|---|
| T1 | "What risk of being late does the system give this issue?" | A, B | `probability_late` |
| T2 | "Will the system flag it as likely late?" | A, B | `predicted_late` |
| T3 | "Which issue of this pair has the higher predicted risk?" (pairs shown side by side) | A, B | `probability_late` |
| T4 | "Name one factor that pushed this issue's predicted risk up." | B (A: "can't tell" is correct) | sign of stored SHAP values |
| T5 | True/false: "Reducing the description length would make this issue less likely to be late." | A, B | **False**: the model shows association, not cause (limitations notice) |
| T6 | True/false: "The numbers in brackets are percentages added to the risk." | B | **False**: they are log-odds contributions (scale note) |
| T7 | "How confident are you in your answers for this issue?" (1–5) | A, B | none (self-report) |
| T8 | "Would you raise this issue at a planning meeting?" (yes/no + one-line reason) | A, B | none (coded afterwards: does the reason cite a shown factor?) |

T5 and T6 test whether explanations cause *misinterpretation*. This is one of the outcomes the spec
(§8.4) asks the project not to assume away.

### 2.4 Questionnaire (after both conditions; 5-point Likert, 1 = strongly disagree)

Adapted from explanation-satisfaction and trust scales in the XAI literature (§4; to be checked).
Every item refers to a real screen element:

1. The "Main factors" sentences helped me understand why the issue got its risk.
2. I could tell which factors pushed the risk up and which pushed it down.
3. The contributions table was easy to read.
4. I understood that the factors are associations, not causes of delay (limitations notice).
5. I understood what "log-odds scale" means well enough to use the numbers.
6. The global feature importance page helped me understand the model as a whole.
7. With the explanation, I would trust the risk figure more / less / the same (3 options).
8. The explanation had the right amount of detail (too little / right / too much).
9. Open: What, if anything, was confusing or misleading?
10. Open: What would you need before using this in a real project?

### 2.5 Analysis (fixed in advance)

- **Primary outcome:** interpretation accuracy, i.e. the share of T1–T6 answered correctly, per
  participant and condition. A vs B is compared with the **Wilcoxon signed-rank test**, giving the
  median paired difference with a bootstrap 95% CI (2,000 resamples, seed 42, as for the models).
- **Secondary:** the misinterpretation rate (T5, T6), the confidence gap (T7 confidence minus
  correctness), and questionnaire medians.
- **Honesty rules:** with n ≈ 15, report effect sizes and CIs, not just p-values. A null or
  negative result is reported as found (CLAUDE.md §5.5).
- **Limitations to state:** small convenience sample, students rather than practising PMs,
  screenshots rather than a real workflow, and a learning effect only partly controlled by
  counterbalancing.

### 2.6 What the group would produce

Ethics application, consent form and information sheet, the committed protocol with issue list
and answer key, a survey form, anonymised response CSV in `reports/rq4_study/` (no personal
data), and the analysis script beside it.

## 3. Option (b) — analytical evaluation, no participants

This option evaluates explanation **quality** against criteria from the XAI-evaluation
literature. Doshi-Velez and Kim call this *functionally grounded* evaluation: no humans, only
checkable properties. It cannot show that people understand better. If chosen, the dissertation
should either reword RQ4 (e.g. "To what extent do the explanations meet established criteria for
understandable explanations?") or answer it indirectly and say so plainly.

Criteria, mapped to what Schedule Guard already measures or could measure from **stored outputs
only**. The criteria names follow the Co-12 properties of Nauta et al. (to be checked).

| Criterion | Question | Evidence | Status |
|---|---|---|---|
| Correctness (faithfulness) | Do explanations match the model? | Additivity within 1e-5 for 17,922 explanations (ADR 0006) | **Done** (stage 6) |
| Traceability | Does every sentence come from a SHAP value? | 89,610 statements trace to stored values | **Done** (stage 6) |
| Display fidelity | Does the user see what is stored? | Displayed = stored tests, plus 30-row hand check | Done (tests); hand check pending |
| Compactness | Is it short enough to read? | Max 5 statements, threshold \|SHAP\| ≥ 0.01; distribution of statement counts | Count from stored explanations |
| Completeness | How much of the score do the shown sentences cover? | Share of total \|SHAP\| covered by the top 5, per explanation (median, IQR) | Computable from stored explanations |
| Consistency | Do similar issues get similar explanations? | Rank agreement of top factors across tolerances (0/1/7) for the same issue; sign stability of each feature's contribution at similar values | Computable from stored explanations |
| Coherence (with domain knowledge) | Do contributions match what PM literature expects? | Direction of the top 10 features vs. expectations from the feature catalogue; flag non-monotonic cases (e.g. project open issues 1,499 → risk up for one issue, 3,596 → down for another) | Needs the catalogue's literature column (owed by the group) |
| Confidence | Is uncertainty communicated? | Calibrated risk shown (ECE 0.018 at 0 days); threshold shown | **Done** (stage 8) |
| Context / non-causal framing | Is the user warned about limits? | Limitations notice on every page; "contributed to" wording enforced in template | **Done** (stage 7) |
| Readability (proxy) | Is the wording plain? | Readability score of the template sentences; jargon check (e.g. "log-odds") | Computable from template text |

**Rules for (b):**

- It reads stored explanations only. It retrains nothing, changes no threshold, and does not
  revisit the test-period metrics, so §5.2–§5.3 are not at risk.
- The extra measures (completeness, consistency, readability) and their reporting rules must be
  committed in a short addendum to `docs/evaluation_protocol.md` **before** they are computed
  (§5.4). A script would then go in `reports/rq4_analytical/`. That is new code, for a later step
  once (b) is approved. It does not change the frozen app.
- Known weaknesses to report: *log-odds* is likely unfamiliar to PM users. The template states
  values but not typical ranges. Some features (e.g. "Assignee's past late share: unknown")
  contribute through missingness, which users may misread.

## 4. Literature to check before citing (from memory, unverified)

- Doshi-Velez, F. and Kim, B. (2017). *Towards a rigorous science of interpretable machine
  learning.* arXiv:1702.08608. Application-, human- and functionally-grounded evaluation.
- Hoffman, R.R., Mueller, S.T., Klein, G. and Litman, J. (2018). *Metrics for explainable AI:
  challenges and prospects.* arXiv:1812.04608. Explanation satisfaction and trust scales.
- Nauta, M. et al. (2023). *From anecdotal evidence to quantitative evaluation methods: a
  systematic review on evaluating explainable AI.* ACM Computing Surveys. Co-12 properties.
- Miller, T. (2019). *Explanation in artificial intelligence: insights from the social sciences.*
  Artificial Intelligence, 267.
- Lundberg, S.M. and Lee, S.-I. (2017). *A unified approach to interpreting model predictions.*
  NeurIPS. SHAP.
- From the spec's own list: Mohammadkhani et al. (2023) and Cao et al. (2025), on how XAI is
  evaluated in software engineering. These support the point that explanation evaluation is
  "less standardised" (spec §2).

## 5. Decisions needed

- [ ] Group + supervisor: option (a), (b), or both.
- [ ] If (a): who applies for ethics approval, and by when; amend CLAUDE.md §11 + ADR.
- [ ] If (b) only: agree the RQ4 wording used in the dissertation.
- [ ] Either way: commit the protocol (§2) or the addendum (§3) before running anything.
