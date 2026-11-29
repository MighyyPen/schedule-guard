"""MongoDB connection helper and ping() health check. Never logs the connection string."""

from __future__ import annotations

import logging

from pymongo import MongoClient
from pymongo.database import Database
from pymongo.errors import PyMongoError

from schedule_guard.config import Settings

logger = logging.getLogger(__name__)

#: Fail fast instead of PyMongo's 30 s default when the server is unreachable.
SERVER_SELECTION_TIMEOUT_MS: int = 5_000


def get_client(settings: Settings) -> MongoClient:
    """Create a MongoClient for ``settings.mongo_uri``.

    The client connects lazily, so this does not touch the network; call :func:`ping`
    to check the server is reachable.
    """
    return MongoClient(
        settings.mongo_uri,
        serverSelectionTimeoutMS=SERVER_SELECTION_TIMEOUT_MS,
        appname="schedule-guard",
    )


def get_database(client: MongoClient, settings: Settings) -> Database:
    """Return the project database named by ``settings.mongo_db_name``."""
    return client[settings.mongo_db_name]


def ping(client: MongoClient) -> bool:
    """Return True if the server answers ``ping``, False otherwise.

    Only the exception class is logged: PyMongo error messages can include host
    names, so the message text is deliberately not logged.
    """
    try:
        client.admin.command("ping")
    except PyMongoError as exc:
        logger.warning("MongoDB ping failed (%s)", type(exc).__name__)
        return False
    return True
