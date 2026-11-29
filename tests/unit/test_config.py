"""Unit tests for schedule_guard.config."""

from pathlib import Path

import pytest

from schedule_guard.config import (
    LATE_TOLERANCE_DAYS,
    RANDOM_SEED,
    SELECTED_PROJECTS,
    ConfigError,
    load_settings,
)

BASE_ENV = {"MONGO_URI": "mongodb://user:secret@localhost:27017", "MONGO_DB_NAME": "sg_test"}


def test_loads_required_and_defaults() -> None:
    s = load_settings(BASE_ENV)
    assert s.mongo_uri == BASE_ENV["MONGO_URI"]
    assert s.mongo_db_name == "sg_test"
    assert s.data_dir == Path("data")


def test_loads_overrides() -> None:
    s = load_settings({**BASE_ENV, "DATA_DIR": "/tmp/x"})
    assert s.data_dir == Path("/tmp/x")


@pytest.mark.parametrize("name", ["MONGO_URI", "MONGO_DB_NAME"])
def test_missing_required_variable_raises(name: str) -> None:
    env = {k: v for k, v in BASE_ENV.items() if k != name}
    with pytest.raises(ConfigError, match=name):
        load_settings(env)


def test_blank_required_variable_raises() -> None:
    with pytest.raises(ConfigError, match="MONGO_URI"):
        load_settings({**BASE_ENV, "MONGO_URI": "   "})


def test_seed_is_fixed() -> None:
    assert RANDOM_SEED == 42
    assert isinstance(RANDOM_SEED, int)


def test_tolerances_fixed_in_code_match_claude_md() -> None:
    assert LATE_TOLERANCE_DAYS == (0, 1, 7)


def test_selected_projects_match_adr_0003() -> None:
    assert SELECTED_PROJECTS == (("RedHat", "JBIDE"), ("Apache", "FLINK"), ("Jira", "JRASERVER"))


@pytest.mark.parametrize("name", ["RANDOM_SEED", "LATE_TOLERANCE_DAYS"])
@pytest.mark.parametrize("value", ["42", "0,1,7", ""])
def test_setting_fixed_in_code_variable_is_rejected(name: str, value: str) -> None:
    with pytest.raises(ConfigError, match=f"Fixed in code.*{name}"):
        load_settings({**BASE_ENV, name: value})


def test_rejection_names_every_fixed_variable_set() -> None:
    with pytest.raises(ConfigError, match="RANDOM_SEED, LATE_TOLERANCE_DAYS"):
        load_settings({**BASE_ENV, "RANDOM_SEED": "1", "LATE_TOLERANCE_DAYS": "1"})


def test_repr_hides_connection_string() -> None:
    assert "secret" not in repr(load_settings(BASE_ENV))
