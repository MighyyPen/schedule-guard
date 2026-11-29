"""Settings from environment variables (Mongo, paths) plus the fixed seed and late tolerances."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

#: Seed for every source of randomness (CLAUDE.md §5.8). Fixed in code, not configurable, so
#: every run and every machine produces the same folds, models and SHAP samples.
RANDOM_SEED: int = 42

#: Late-label tolerances in days (CLAUDE.md §2). Fixed in code, not configurable: they are part
#: of the label definition, so changing them needs group agreement and an ADR (CLAUDE.md §12).
LATE_TOLERANCE_DAYS: tuple[int, ...] = (0, 1, 7)

#: The (Jira repository, project key) pairs studied (ADR 0003, approved 2026-10-22). Fixed in code:
#: changing them changes the dataset every result is computed on.
SELECTED_PROJECTS: tuple[tuple[str, str], ...] = (
    ("RedHat", "JBIDE"),
    ("Apache", "FLINK"),
    ("Jira", "JRASERVER"),
)

DEFAULT_DATA_DIR: str = "data"

REQUIRED_VARS: tuple[str, ...] = ("MONGO_URI", "MONGO_DB_NAME")

#: Variables that used to be settings but are now fixed in code; setting one is an error so a
#: stale .env cannot silently appear to change the label definition.
FIXED_IN_CODE_VARS: tuple[str, ...] = ("RANDOM_SEED", "LATE_TOLERANCE_DAYS")


class ConfigError(RuntimeError):
    """Raised when a required setting is missing or a fixed-in-code variable is set."""


@dataclass(frozen=True)
class Settings:
    """Validated, immutable project settings.

    ``mongo_uri`` is excluded from ``repr`` so the connection string never ends up in logs.
    """

    mongo_uri: str = field(repr=False)
    mongo_db_name: str
    data_dir: Path


def load_settings(env: Mapping[str, str] | None = None) -> Settings:
    """Build :class:`Settings` from ``env`` (defaults to ``os.environ``).

    Pure apart from reading ``os.environ`` when ``env`` is None; does not read ``.env``
    (see :func:`get_settings`).

    Raises:
        ConfigError: if a required variable is missing/empty, or a variable that is fixed
            in code (see ``FIXED_IN_CODE_VARS``) is set.
    """
    env = os.environ if env is None else env

    missing = [name for name in REQUIRED_VARS if not env.get(name, "").strip()]
    if missing:
        raise ConfigError(
            f"Missing required environment variable(s): {', '.join(missing)}. "
            "Copy .env.example to .env and fill them in."
        )

    fixed = [name for name in FIXED_IN_CODE_VARS if name in env]
    if fixed:
        raise ConfigError(
            f"Fixed in code (schedule_guard.config), must not be set: {', '.join(fixed)}. "
            "Remove from your environment/.env."
        )

    data_dir_raw = env.get("DATA_DIR", "").strip() or DEFAULT_DATA_DIR

    return Settings(
        mongo_uri=env["MONGO_URI"].strip(),
        mongo_db_name=env["MONGO_DB_NAME"].strip(),
        data_dir=Path(data_dir_raw),
    )


def get_settings() -> Settings:
    """Load ``.env`` (if present, without overriding real env vars) and return settings."""
    load_dotenv(override=False)
    return load_settings()
