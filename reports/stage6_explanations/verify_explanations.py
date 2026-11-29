"""Stage 6 check: every stored explanation is complete, additive and traceable.

For each current XGBoost model:

- the explanation ids equal its test prediction ids, and display ids match;
- additivity: ``|base + sum(stored SHAP) - model_output|`` is at most 1e-5, with the count
  above 1e-6 also given (ADR 0006);
- traceability: every statement regenerates exactly from its stored contribution, and its
  wording is correlational;
- 30 random explanations recomputed from the model file equal the stored documents.

Writes ``verification.txt`` next to this script; exits non-zero on any failure.
Usage: ``python reports/stage6_explanations/verify_explanations.py`` (database running).
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from schedule_guard.config import RANDOM_SEED, get_settings
from schedule_guard.db.client import get_client, get_database
from schedule_guard.explain.explanations import recompute
from schedule_guard.explain.shap_values import ADDITIVITY_TOLERANCE, ORIGINAL_TOLERANCE
from schedule_guard.explain.template import statement

OUT = Path(__file__).resolve().parent / "verification.txt"


def main() -> int:
    settings = get_settings()
    db = get_database(get_client(settings), settings)
    lines, failures = [], 0
    for m in db.models.find({"model_type": "xgboost", "current": True}).sort("tolerance_days", 1):
        v, t = m["model_version"], m["tolerance_days"]
        preds = {
            p["_id"]: p
            for p in db.predictions.find(
                {"model_version": v, "tolerance_days": t, "split": "test"},
                {"display_id": 1, "issue_id": 1},
            )
        }
        n = over6 = over5 = bad_trace = bad_word = bad_ids = n_statements = 0
        max_err = 0.0
        for e in db.explanations.find({"model_version": v, "tolerance_days": t}):
            n += 1
            p = preds.get(e["_id"])
            bad_ids += p is None or p["display_id"] != e["display_id"]
            err = abs(
                e["base_value"] + sum(c["shap"] for c in e["contributions"]) - e["model_output"]
            )
            max_err = max(max_err, err)
            over6 += err > ORIGINAL_TOLERANCE
            over5 += err > ADDITIVITY_TOLERANCE
            by_f = {c["feature"]: c for c in e["contributions"]}
            for s in e["statements"]:
                n_statements += 1
                c = by_f.get(s["feature"])
                bad_trace += (
                    c is None
                    or c["shap"] != s["shap"]
                    or s["text"] != statement(c["feature"], c["value"], c["shap"])
                )
                bad_word += bool(re.search(r"\bcaus", s["text"], re.IGNORECASE))
        missing = len(preds) - n
        sample = list(
            db.explanations.aggregate([{"$match": {"model_version": v}}, {"$sample": {"size": 30}}])
        )
        bad_recompute = 0
        for stored in sample:
            fresh = recompute(db, stored["issue_id"], v, settings.data_dir)
            stored.pop("created_at", None)
            bad_recompute += fresh != stored
        failures += over5 + bad_trace + bad_word + bad_ids + abs(missing) + bad_recompute
        lines += [
            f"{v} ({t}d): {n} explanations for {len(preds)} test predictions (missing {missing})",
            f"  additivity: max {max_err:.3e}; above 1e-6: {over6}; above 1e-5: {over5}",
            f"  statements: {n_statements}; not traceable: {bad_trace}; causal wording: {bad_word}",
            f"  id/display mismatches: {bad_ids}; recomputed 30, differing: {bad_recompute}",
        ]
    lines.append(
        f"failures: {failures} (sample seed note: MongoDB $sample, seed {RANDOM_SEED} "
        "not applicable)"
    )
    OUT.write_text("\n".join(lines) + "\n")
    print(OUT.read_text())
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
