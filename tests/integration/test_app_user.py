"""Integration: the app's database user can read but MongoDB refuses every write (CLAUDE.md §8)."""

import os

import pytest
from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.errors import OperationFailure

load_dotenv(override=False)


@pytest.fixture
def app_db():
    uri, name = os.environ.get("MONGO_APP_URI", ""), os.environ.get("MONGO_DB_NAME", "")
    if not uri or not name:
        pytest.skip("MONGO_APP_URI / MONGO_DB_NAME not set (run `make db-app-user`)")
    client = MongoClient(uri, serverSelectionTimeoutMS=5000)
    yield client[name]
    client.close()


def test_app_user_can_read(app_db) -> None:
    app_db.predictions.find_one()  # does not raise


@pytest.mark.parametrize(
    "write",
    [
        lambda db: db.predictions.insert_one({"probe": 1}),
        lambda db: db.explanations.update_one({}, {"$set": {"probe": 1}}),
        lambda db: db.models.replace_one({"_id": "none"}, {"probe": 1}, upsert=True),
        lambda db: db.feature_importance.delete_many({}),
        lambda db: db.drop_collection("labels"),
        lambda db: db.create_collection("probe"),
    ],
    ids=["insert", "update", "upsert", "delete", "drop", "create"],
)
def test_app_user_cannot_write(app_db, write) -> None:
    with pytest.raises(OperationFailure) as exc:
        write(app_db)
    assert exc.value.code == 13  # Unauthorized
