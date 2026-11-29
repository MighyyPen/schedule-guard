"""Unit tests for schedule_guard.db.bootstrap's ``.env`` lines (no running MongoDB needed)."""

from urllib.parse import urlparse

from schedule_guard.db import bootstrap


def _env(lines: list[str]) -> dict[str, str]:
    return dict(line.split("=", 1) for line in lines if "=" in line and not line.startswith("#"))


def test_env_lines_include_every_login() -> None:
    env = _env(bootstrap.env_lines("pipe", "adm", "tst"))
    assert set(env) == {
        "MONGO_URI",
        "MONGO_DB_NAME",
        "MONGO_ADMIN_URI",
        "MONGO_TEST_URI",
        "DATA_DIR",
    }
    assert urlparse(env["MONGO_URI"]).username == "sg_pipeline"
    assert urlparse(env["MONGO_ADMIN_URI"]).username == "sg_admin"
    assert urlparse(env["MONGO_TEST_URI"]).username == "sg_test"


def test_test_uri_points_at_a_test_database() -> None:
    """Integration tests refuse a database whose name does not end in ``_test``."""
    env = _env(bootstrap.env_lines("pipe", "adm", "tst"))
    test_db = urlparse(env["MONGO_TEST_URI"]).path.lstrip("/")
    assert test_db == bootstrap.TEST_DB_NAME
    assert test_db.endswith("_test")
    assert test_db != env["MONGO_DB_NAME"]


def test_passwords_are_url_quoted() -> None:
    env = _env(bootstrap.env_lines("p@ss/1", "a:b", "t%st"))
    assert urlparse(env["MONGO_URI"]).password == "p%40ss%2F1"
    assert urlparse(env["MONGO_ADMIN_URI"]).password == "a%3Ab"
    assert urlparse(env["MONGO_TEST_URI"]).password == "t%25st"
