"""Unit tests for schedule_guard.db.client (no running MongoDB needed)."""

import logging
from unittest.mock import MagicMock

import pytest
from pymongo.errors import ServerSelectionTimeoutError

from schedule_guard.config import load_settings
from schedule_guard.db.client import get_client, ping

URI = "mongodb://user:secret@db.example.invalid:27017"


def test_ping_true_when_server_answers() -> None:
    client = MagicMock()
    assert ping(client) is True
    client.admin.command.assert_called_once_with("ping")


def test_ping_false_and_no_secret_in_logs(caplog: pytest.LogCaptureFixture) -> None:
    client = MagicMock()
    client.admin.command.side_effect = ServerSelectionTimeoutError(f"cannot reach {URI}")
    with caplog.at_level(logging.DEBUG):
        assert ping(client) is False
    assert "secret" not in caplog.text
    assert "db.example.invalid" not in caplog.text


def test_get_client_is_lazy() -> None:
    settings = load_settings({"MONGO_URI": URI, "MONGO_DB_NAME": "sg_test"})
    client = get_client(settings)  # must not raise: no network until first operation
    client.close()
