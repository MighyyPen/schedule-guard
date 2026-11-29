"""Create the Streamlit app's **read-only** database user and add its URI to ``.env``.

The prototype must never write to the database (CLAUDE.md §8). Instead of relying on the app's
code alone, it connects as ``sg_app``, which holds only the ``read`` role on the project
database, so any write is refused by MongoDB itself (``tests/integration/test_app_user.py``).

Run once: ``make db-app-user`` (needs ``MONGO_ADMIN_URI`` in ``.env``). The password is random
and written only to ``.env``.
"""

from __future__ import annotations

import os
import secrets
import sys
from pathlib import Path
from urllib.parse import quote_plus

from dotenv import dotenv_values
from pymongo import MongoClient
from pymongo.errors import OperationFailure

ENV_PATH = Path(".env")
USER = "sg_app"


def app_uri(password: str, db_name: str, host: str = "127.0.0.1", port: int | None = None) -> str:
    """Connection string for the read-only app user (pure, for testing)."""
    port = port or int(os.environ.get("SG_MONGO_PORT", "27018"))
    return f"mongodb://{USER}:{quote_plus(password)}@{host}:{port}/{db_name}"


def main() -> int:
    env = dotenv_values(ENV_PATH)
    if env.get("MONGO_APP_URI"):
        print(".env already has MONGO_APP_URI; nothing to do.")
        return 0
    if not env.get("MONGO_ADMIN_URI") or not env.get("MONGO_DB_NAME"):
        print("MONGO_ADMIN_URI and MONGO_DB_NAME must be in .env (run `make db-init` first).")
        return 1
    db_name = env["MONGO_DB_NAME"]
    password = secrets.token_urlsafe(24)
    admin: MongoClient = MongoClient(env["MONGO_ADMIN_URI"], serverSelectionTimeoutMS=5000)
    try:
        admin[db_name].command(
            "createUser", USER, pwd=password, roles=[{"role": "read", "db": db_name}]
        )
    except OperationFailure as exc:
        print(f"Could not create {USER} ({exc.code}); does it already exist?", file=sys.stderr)
        return 1
    finally:
        admin.close()
    with ENV_PATH.open("a") as f:
        f.write(f"MONGO_APP_URI={app_uri(password, db_name)}\n")
    print(f"{USER} created with the read role only; MONGO_APP_URI appended to {ENV_PATH}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
