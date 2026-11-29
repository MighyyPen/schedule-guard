"""Stage 7 check on the real database: displayed = stored for 30 sampled issues, plus the
hand-check list (CLAUDE.md §8: "tested automatically; 30 also checked by hand").

Starts the app as the read-only user (``MONGO_APP_URI``), samples 30 test-period issues of the
0-day XGBoost model (seed 42), and compares in Chromium: risk, flag, commitment date, every
statement, the top-10 contributions table and the raw score. Writes, next to this script:

- ``real_app_check.txt``: the automated comparison;
- ``hand_check_list.csv``: the same 30 issues with URL and stored values, for a person to check
  by eye (fill in the ``checked_by`` / ``matches`` columns).

Usage: ``python reports/stage7_app/check_real_app.py`` (database running).
"""

from __future__ import annotations

import csv
import os
import random
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from dotenv import load_dotenv
from playwright.sync_api import sync_playwright
from pymongo import MongoClient

from schedule_guard import app_queries as q
from schedule_guard import app_view as v
from schedule_guard.config import RANDOM_SEED
from schedule_guard.explain.template import value_text

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
PORT = 8611
N = 30


def main() -> int:
    load_dotenv(ROOT / ".env", override=False)
    uri, name = os.environ["MONGO_APP_URI"], os.environ["MONGO_DB_NAME"]
    db = MongoClient(uri)[name]
    model = q.current_model(db, 0)
    ids = sorted(
        db.predictions.distinct(
            "display_id", {"model_version": model["model_version"], "split": "test"}
        )
    )
    sample = random.Random(RANDOM_SEED).sample(ids, N)

    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "streamlit",
            "run",
            str(ROOT / "app" / "main.py"),
            "--server.headless",
            "true",
            "--server.port",
            str(PORT),
        ],
        cwd=ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    base = f"http://127.0.0.1:{PORT}"
    try:
        for _ in range(60):
            try:
                if urllib.request.urlopen(f"{base}/_stcore/health", timeout=2).status == 200:
                    break
            except OSError:
                time.sleep(1)
        lines, hand, mismatches = [], [], 0
        with sync_playwright() as p:
            page = p.chromium.launch().new_page(viewport={"width": 1280, "height": 900})
            for did in sample:
                pred, expl = q.issue(db, did, model["model_version"], 0)
                url = f"{base}/issue?issue={did}&tolerance=0"
                page.goto(url)
                page.wait_for_selector("#contributions-table tbody tr", timeout=60_000)
                body = page.inner_text("body")
                shown = page.eval_on_selector_all(
                    "#contributions-table tbody tr",
                    "rows => rows.map(r => Array.from(r.cells).map(c => c.innerText.trim()))",
                )[:10]
                expected = [
                    [
                        v.feature_label(c["feature"]),
                        value_text(c["feature"], c["value"]),
                        v.fmt_signed(c["shap"]),
                        str(c["rank"]),
                    ]
                    for c in expl["contributions"][:10]
                ]
                checks = {
                    "risk": v.fmt_probability(pred["probability_late"]) in body,
                    "flag": ("Yes" if pred["predicted_late"] else "No") in body,
                    "date": v.fmt_date(pred["snapshot_time"]) in body,
                    "statements": all(s["text"] in body for s in expl["statements"]),
                    "contributions": shown == expected,
                    "raw_score": v.fmt_signed(expl["model_output"]) in body,
                }
                bad = [k for k, ok in checks.items() if not ok]
                mismatches += bool(bad)
                lines.append(f"{did}: {'OK' if not bad else 'MISMATCH ' + ','.join(bad)}")
                hand.append(
                    {
                        "display_id": did,
                        "url_path": f"/issue?issue={did}&tolerance=0",
                        "stored_risk": v.fmt_probability(pred["probability_late"]),
                        "stored_flag": "Yes" if pred["predicted_late"] else "No",
                        "stored_committed_on": v.fmt_date(pred["snapshot_time"]),
                        "stored_top_factor": v.feature_label(expl["contributions"][0]["feature"]),
                        "stored_top_contribution": v.fmt_signed(expl["contributions"][0]["shap"]),
                        "stored_raw_score": v.fmt_signed(expl["model_output"]),
                        "checked_by": "",
                        "matches": "",
                    }
                )
    finally:
        proc.terminate()
    lines.append(f"{N} issues checked automatically; mismatches: {mismatches}")
    (OUT / "real_app_check.txt").write_text("\n".join(lines) + "\n")
    with (OUT / "hand_check_list.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(hand[0]))
        w.writeheader()
        w.writerows(hand)
    print("\n".join(lines[-3:]))
    return 0 if mismatches == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
