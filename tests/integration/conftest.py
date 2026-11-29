"""Fixtures for tests that need a real MongoDB.

Set ``MONGO_TEST_URI`` (including the database name, e.g.
``mongodb://user:pw@127.0.0.1:27018/schedule_guard_test``) to run them; otherwise they skip.
The test database is dropped before and after each test, so never point this at real data.
"""

import os

import pytest
from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.uri_parser import parse_uri

load_dotenv(override=False)


@pytest.fixture
def test_db():
    uri = os.environ.get("MONGO_TEST_URI", "").strip()
    if not uri:
        pytest.skip("MONGO_TEST_URI not set")
    name = parse_uri(uri).get("database")
    if not name or not name.endswith("_test"):
        pytest.fail("MONGO_TEST_URI must name a database ending in '_test'")
    client: MongoClient = MongoClient(uri, serverSelectionTimeoutMS=5000)
    db = client[name]
    for c in db.list_collection_names():
        db.drop_collection(c)
    yield db
    for c in db.list_collection_names():
        db.drop_collection(c)
    client.close()
