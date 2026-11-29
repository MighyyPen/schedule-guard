"""Integration: JSON Schema validators accept normalised records and reject malformed ones."""

from datetime import datetime

import pytest
from pymongo.errors import DuplicateKeyError, WriteError

from schedule_guard.clean.exclusions import exclusion_record
from schedule_guard.clean.normalise import normalise_issue
from schedule_guard.db.schemas import INDEXES, SCHEMAS, ensure_collections
from tests.unit.test_normalise import FIDS, raw


def test_ensure_collections_is_idempotent(test_db) -> None:
    ensure_collections(test_db)
    ensure_collections(test_db)
    assert set(SCHEMAS) <= set(test_db.list_collection_names())
    for name, idx in INDEXES.items():
        assert len(test_db[name].index_information()) == 1 + len(idx)  # + default _id


def test_normalised_records_pass_validation(test_db) -> None:
    ensure_collections(test_db)
    n = normalise_issue(raw(), "R", FIDS)
    test_db.issues.insert_one(n.issue)
    test_db.issue_changes.insert_many(n.changes)
    test_db.comments.insert_many(n.comments)
    test_db.versions.insert_many(n.versions)
    test_db.exclusions.insert_one(exclusion_record("R:9", "P", "missing_created", "run"))
    test_db.raw_issues.insert_one(
        {"_id": "R:123", "issue_id": "R:123", "repo": "R", "project": "P", "doc": raw()}
    )
    assert test_db.issues.count_documents({}) == 1


@pytest.mark.parametrize(
    ("change", "why"),
    [
        ({"created": "2020-01-01"}, "string instead of date"),
        ({"summary_length": "5"}, "string instead of int"),
        ({"unexpected": 1}, "unknown field"),
        ({"reporter_id": 42}, "int instead of string"),
    ],
)
def test_malformed_issue_is_rejected(test_db, change: dict, why: str) -> None:
    ensure_collections(test_db)
    doc = {**normalise_issue(raw(), "R", FIDS).issue, **change}
    with pytest.raises(WriteError):
        test_db.issues.insert_one(doc)


def test_missing_required_field_is_rejected(test_db) -> None:
    ensure_collections(test_db)
    doc = normalise_issue(raw(), "R", FIDS).issue
    del doc["created"]
    with pytest.raises(WriteError):
        test_db.issues.insert_one(doc)


def test_change_uniqueness_index(test_db) -> None:
    ensure_collections(test_db)
    c = normalise_issue(raw(), "R", FIDS).changes[0]
    test_db.issue_changes.insert_one(dict(c))
    with pytest.raises(DuplicateKeyError):
        test_db.issue_changes.insert_one(dict(c))


def test_dates_round_trip_as_naive_utc(test_db) -> None:
    ensure_collections(test_db)
    test_db.issues.insert_one(normalise_issue(raw(), "R", FIDS).issue)
    got = test_db.issues.find_one({"_id": "R:123"})
    assert got["created"] == datetime(2020, 1, 1, 8, 0)
