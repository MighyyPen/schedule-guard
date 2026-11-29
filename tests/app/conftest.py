"""Fixtures for browser tests of the Streamlit app (Playwright + axe-core).

The test database is filled by the real pipeline code (train, store, explain) run on a small
synthetic table, so the mock data follows the field contract exactly (CLAUDE.md §7). The app is
started as a subprocess against that database, and tests compare what the browser shows with
what is stored. Needs ``MONGO_TEST_URI`` and Playwright's Chromium (``make test-app``).
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pandas as pd
import pytest
from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.uri_parser import parse_uri

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env", override=False)


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def seed(db, tmp: Path, n_issues: int = 600) -> None:
    """Fill ``db`` through the real pipeline on a synthetic table (contract-exact data)."""
    import schedule_guard.models.train as tr
    from schedule_guard.db.schemas import ensure_collections
    from schedule_guard.explain.explanations import explain_model
    from schedule_guard.models.search import sample_configs
    from schedule_guard.models.store import store
    from tests.leakage.test_training_ignores_test import CUTOFF, synthetic_table

    for c in db.list_collection_names():
        db.drop_collection(c)
    ensure_collections(db)
    table = synthetic_table(n_issues)
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(tr, "sample_configs", lambda m: sample_configs(m, n=2))
        models = tr.train_all(table, ("xgboost",), (0, 1, 7), CUTOFF, n_jobs=1)
    store(db, models, table, CUTOFF, tmp / "models")
    now = pd.Timestamp("2026-01-01").to_pydatetime()
    for m in db.models.find({"model_type": "xgboost", "current": True}):
        explain_model(db, m, table, now)


@pytest.fixture(scope="session")
def app_db(tmp_path_factory):
    uri = os.environ.get("MONGO_TEST_URI", "").strip()
    if not uri:
        pytest.skip("MONGO_TEST_URI not set")
    name = parse_uri(uri).get("database")
    assert name and name.endswith("_test"), "MONGO_TEST_URI must name a *_test database"
    client = MongoClient(uri, serverSelectionTimeoutMS=5000)
    db = client[name]
    seed(db, tmp_path_factory.mktemp("app"))
    yield uri, name, db
    for c in db.list_collection_names():
        db.drop_collection(c)
    client.close()


@pytest.fixture(scope="session")
def app_url(app_db):
    uri, name, _ = app_db
    port = _free_port()
    env = {
        **os.environ,
        "MONGO_APP_URI": uri,
        "MONGO_DB_NAME": name,
        "STREAMLIT_BROWSER_GATHER_USAGE_STATS": "false",
    }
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
            str(port),
        ],
        cwd=ROOT,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    base = f"http://127.0.0.1:{port}"
    for _ in range(60):
        try:
            if urllib.request.urlopen(f"{base}/_stcore/health", timeout=2).status == 200:
                break
        except OSError:
            time.sleep(1)
    else:
        proc.kill()
        pytest.fail("Streamlit did not start")
    yield base
    proc.terminate()
    proc.wait(timeout=10)


@pytest.fixture(scope="session")
def browser():
    pw = pytest.importorskip("playwright.sync_api")
    with pw.sync_playwright() as p:
        try:
            b = p.chromium.launch()
        except Exception as exc:  # browsers not installed
            pytest.skip(
                f"Chromium not available ({type(exc).__name__}); run `playwright install chromium`"
            )
        yield b
        b.close()


@pytest.fixture
def page(browser):
    ctx = browser.new_context(viewport={"width": 1280, "height": 900})
    pg = ctx.new_page()
    yield pg
    ctx.close()


AXE = (Path(__file__).parent / "vendor" / "axe.min.js").read_text()
