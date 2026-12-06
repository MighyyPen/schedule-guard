# 0006 — Additivity tolerance for 32-bit TreeSHAP

- **Status:** Accepted — approved by Marvel on 2026-10-24
- **Changes:** `docs/evaluation_protocol.md` §8 (the additivity tolerance)

## Context

The protocol (§8) required `|base_value + Σ SHAP − raw model output| ≤ 1e-6` for every stored
explanation. That figure was set before XGBoost's numerical precision had been measured.

Before any explanation was stored, TreeSHAP was run on the three current XGBoost models over
the 5,974 test-period issues each:

| Tolerance | Max gap | Gaps > 1e-6 |
|---|---:|---:|
| 0 days | 1.31e-6 | 21 |
| 1 day | 1.91e-6 | 137 |
| 7 days | 1.31e-6 | 1 |

That is 159 of 17,922 (0.9%) above 1e-6, and none above 2e-6.

`shap` 0.51 returns values identical to XGBoost's own built-in TreeSHAP (difference exactly 0),
so the gap is not an error in the explanation method. XGBoost stores and adds its trees in
32-bit floats, which carry about 7 significant digits. With raw outputs between −2.2 and 1.4 and
37 terms summed (base plus 36 features), gaps of a few millionths are ordinary rounding.

## Decision

- **New tolerance:** additivity holds when the gap is **≤ 1e-5**. That is about 5× the largest
  gap observed and still five orders of magnitude below the smallest SHAP value that a
  statement reports (±0.01 on the log-odds scale).
- **Both counts reported:** every stored explanation keeps its exact `additivity_error`. The
  final report gives the number above 1e-6 as well as above 1e-5, so the original rule's result
  stays visible.

## Why this is not tuning to results

- The change concerns floating-point precision, not model performance or any outcome measure.
- It was decided from the method's numerical behaviour, before any explanation was stored or
  shown, and before any test-period metric was computed.
- A gap above 1e-5 would still fail the test and be reported.

## Consequences

- `tests/explain/` checks every stored explanation at 1e-5.
- The stage 6 note and the final report state both counts.

## Correction (2026-10-24, same day)

The pre-measurement in the table above summed the SHAP values in 32-bit floats, which added
rounding of its own. The stored explanations sum in 64-bit, which is the correct measure of the
model's own gap. On the stored explanations (`reports/stage6_explanations/verification.txt`):

| Tolerance | Max gap | Gaps > 1e-6 | Gaps > 1e-5 |
|---|---:|---:|---:|
| 0 days | 1.29e-6 | 21 | 0 |
| 1 day | 1.83e-6 | 123 | 0 |
| 7 days | 1.28e-6 | 1 | 0 |

145 of 17,922 (0.8%) are above 1e-6, not 159. The decision is unchanged.

**Limit found while testing:** 32-bit gaps grow with the size of the raw output. A deliberately
extreme test model with outputs around ±11 reached 1.2e-5. The real models' outputs lie between
−2.2 and 1.4. A future model with much more extreme scores would need this tolerance revisited
by ADR (`tests/explain/test_explanations.py::test_rounding_grows_with_output_size`).

Maintained by Group 11
