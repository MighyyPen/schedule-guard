"""Stage 8 reproducibility check: a clean rebuild must reproduce every stored output exactly.

Compares the original database with one rebuilt from a fresh clone (``make db-init`` +
``make reproduce`` on an empty MongoDB):

- labels: same labelled issues, same ``days_late``;
- models: the same current model versions;
- predictions: every probability identical, or within 1e-12 with no decision changed (each
  model's status is stated: bit-identical or numerically identical);
- explanations: identical apart from ``created_at``;
- feature importance: identical.

Usage: ``python reports/stage8_final/compare_rebuild.py <original .env> <rebuilt .env>``.
Writes ``rebuild_check.txt``; exits non-zero on any difference.
"""

from __future__ import annotations

import sys
from pathlib import Path

from dotenv import dotenv_values
from pymongo import MongoClient

OUT = Path(__file__).resolve().parent / "rebuild_check.txt"

#: Last-digit noise allowed for predictions, stated per model. scikit-learn's random forest sums
#: tree probabilities across threads (n_jobs > 1) in run-dependent order, which changes the last
#: bit; any decision flip still fails.
FLOAT_TOLERANCE = 1e-12


def _db(env_path: str):
    env = dotenv_values(env_path)
    return MongoClient(env["MONGO_URI"], serverSelectionTimeoutMS=5000)[env["MONGO_DB_NAME"]]


def main(a_env: str, b_env: str) -> int:
    a, b = _db(a_env), _db(b_env)
    lines, diffs = [], 0

    la = {d["_id"]: d["days_late"] for d in a.labels.find({}, {"days_late": 1})}
    lb = {d["_id"]: d["days_late"] for d in b.labels.find({}, {"days_late": 1})}
    d = int(la != lb)
    diffs += d
    lines.append(f"labels: {len(la)} vs {len(lb)}; identical: {not d}")

    va = sorted(m["_id"] for m in a.models.find({"current": True}))
    vb = sorted(m["_id"] for m in b.models.find({"current": True}))
    d = int(va != vb)
    diffs += d
    lines.append(f"current model versions: {len(va)} vs {len(vb)}; identical: {not d}")

    for v in va:
        q = {"model_version": v}
        pa = {
            p["_id"]: (p["probability_late"], p["predicted_late"])
            for p in a.predictions.find(q, {"probability_late": 1, "predicted_late": 1})
        }
        pb = {
            p["_id"]: (p["probability_late"], p["predicted_late"])
            for p in b.predictions.find(q, {"probability_late": 1, "predicted_late": 1})
        }
        same_rows = pa.keys() == pb.keys()
        gap = max((abs(pa[k][0] - pb[k][0]) for k in pa), default=0.0) if same_rows else 1.0
        flips = sum(pa[k][1] != pb[k][1] for k in pa) if same_rows else len(pa)
        if same_rows and gap == 0:
            status = "bit-identical"
        elif same_rows and gap <= FLOAT_TOLERANCE and flips == 0:
            status = f"numerically identical (max |diff| {gap:.1e}, 0 decision flips)"
        else:
            status = f"DIFFERENT (max |diff| {gap:.1e}, decision flips {flips})"
            diffs += 1
        lines.append(f"  predictions {v}: {len(pa)} vs {len(pb)}; {status}")

    ea = {e["_id"]: e for e in a.explanations.find({}, {"created_at": 0})}
    eb = {e["_id"]: e for e in b.explanations.find({}, {"created_at": 0})}
    differing = sum(ea[k] != eb.get(k) for k in ea) + len(set(eb) - set(ea))
    diffs += differing
    lines.append(f"explanations: {len(ea)} vs {len(eb)}; differing: {differing}")

    ia = sorted((f["_id"], f["mean_abs_shap"]) for f in a.feature_importance.find())
    ib = sorted((f["_id"], f["mean_abs_shap"]) for f in b.feature_importance.find())
    d = int(ia != ib)
    diffs += d
    lines.append(f"feature importance: {len(ia)} vs {len(ib)} rows; identical: {not d}")

    lines.append(f"differences: {diffs}")
    OUT.write_text("\n".join(lines) + "\n")
    print(OUT.read_text())
    return 0 if diffs == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
