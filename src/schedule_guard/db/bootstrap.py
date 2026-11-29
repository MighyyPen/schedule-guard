"""Create the project's MongoDB users and write their connection string to ``.env``.

Run once against a fresh project instance (``make db-init``). It uses MongoDB's localhost
exception, which allows creating the first user on an ``--auth`` server that has no users yet.

- ``sg_admin``: ``root`` on ``admin`` — administration only, never used by the pipeline.
- ``sg_pipeline``: ``readWrite`` + ``dbAdmin`` on the project database — the pipeline's account.
- ``sg_test``: ``readWrite`` + ``dbAdmin`` on ``schedule_guard_test`` — integration tests only
  (``MONGO_TEST_URI``), so ``make test`` runs them instead of skipping.

Passwords are random, written only to ``.env`` (gitignored) and never printed or logged.
"""

from __future__ import annotations

import os
import secrets
import sys
from pathlib import Path
from urllib.parse import quote_plus

from pymongo import MongoClient
from pymongo.errors import OperationFailure

ENV_PATH = Path(".env")
HOST = "127.0.0.1"
#: Same variable as scripts/mongo_local.sh, so a second instance can run alongside.
PORT = int(os.environ.get("SG_MONGO_PORT", "27018"))
DB_NAME = "schedule_guard"
#: Integration tests refuse any database whose name does not end in ``_test``.
TEST_DB_NAME = f"{DB_NAME}_test"


def env_lines(pipeline_password: str, admin_password: str, test_password: str) -> list[str]:
    """The ``.env`` lines for the given passwords (pure, for testing)."""
    uri = f"mongodb://sg_pipeline:{quote_plus(pipeline_password)}@{HOST}:{PORT}/{DB_NAME}"
    admin = f"mongodb://sg_admin:{quote_plus(admin_password)}@{HOST}:{PORT}/admin"
    test = f"mongodb://sg_test:{quote_plus(test_password)}@{HOST}:{PORT}/{TEST_DB_NAME}"
    return [
        "# Written by `make db-init`. Never commit this file.",
        f"MONGO_URI={uri}",
        f"MONGO_DB_NAME={DB_NAME}",
        f"MONGO_ADMIN_URI={admin}",
        f"MONGO_TEST_URI={test}",
        "DATA_DIR=data",
    ]


def main() -> int:
    if ENV_PATH.exists() and "MONGO_URI=" in ENV_PATH.read_text():
        print(".env already has MONGO_URI; refusing to overwrite. Remove it to re-initialise.")
        return 1
    admin_pw, pipeline_pw, test_pw = (secrets.token_urlsafe(24) for _ in range(3))
    client: MongoClient = MongoClient(HOST, PORT, serverSelectionTimeoutMS=5000)
    try:
        client.admin.command(
            "createUser", "sg_admin", pwd=admin_pw, roles=[{"role": "root", "db": "admin"}]
        )
    except OperationFailure as exc:
        print(f"Could not create users ({exc.code}): is this a fresh instance?", file=sys.stderr)
        return 1
    finally:
        client.close()

    admin: MongoClient = MongoClient(
        HOST, PORT, username="sg_admin", password=admin_pw, authSource="admin"
    )
    admin[DB_NAME].command(
        "createUser",
        "sg_pipeline",
        pwd=pipeline_pw,
        roles=[{"role": "readWrite", "db": DB_NAME}, {"role": "dbAdmin", "db": DB_NAME}],
    )
    admin[TEST_DB_NAME].command(
        "createUser",
        "sg_test",
        pwd=test_pw,
        roles=[
            {"role": "readWrite", "db": TEST_DB_NAME},
            {"role": "dbAdmin", "db": TEST_DB_NAME},
        ],
    )
    admin.close()

    ENV_PATH.write_text("\n".join(env_lines(pipeline_pw, admin_pw, test_pw)) + "\n")
    ENV_PATH.chmod(0o600)
    print(f"Users created; credentials written to {ENV_PATH} (mode 600).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
