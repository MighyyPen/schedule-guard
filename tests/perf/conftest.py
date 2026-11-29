"""Perf tests reuse the app fixtures (test database, running app, Chromium page)."""

from tests.app.conftest import app_db, app_url, browser, page  # noqa: F401
