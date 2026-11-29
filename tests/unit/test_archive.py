"""Unit tests for schedule_guard.ingest.archive using a synthetic mongodump archive."""

import gzip
import io
import struct

import bson
import pytest

from schedule_guard.ingest.archive import MAGIC, ArchiveFormatError, iter_archive

TERM = struct.pack("<I", 0xFFFFFFFF)


def _ns(db: str, coll: str, eof: bool = False) -> bytes:
    return bson.encode({"db": db, "collection": coll, "EOF": eof, "CRC": bson.Int64(0)})


def build_archive(blocks: list[tuple[str, str, list[dict]]]) -> bytes:
    """Build an archive with interleaved blocks, then an EOF header per collection."""
    out = io.BytesIO()
    out.write(struct.pack("<I", MAGIC))
    out.write(bson.encode({"version": "0.1", "concurrent_collections": 4}))
    for coll in sorted({c for _, c, _ in blocks}):
        out.write(bson.encode({"db": "JiraReposAnon", "collection": coll, "metadata": "{}"}))
    out.write(TERM)
    for db, coll, docs in blocks:
        out.write(_ns(db, coll))
        for d in docs:
            out.write(bson.encode(d))
        out.write(TERM)
    for db, coll in sorted({(db, c) for db, c, _ in blocks}):
        out.write(_ns(db, coll, eof=True))
        out.write(TERM)
    return out.getvalue()


BLOCKS = [
    ("JiraReposAnon", "Apache", [{"key": "A-1"}, {"key": "A-2"}]),
    ("JiraReposAnon", "Spring", [{"key": "S-1"}]),
    ("JiraReposAnon", "Apache", [{"key": "A-3"}]),
]


def test_yields_all_docs_in_order_with_collection() -> None:
    docs = list(iter_archive(io.BytesIO(build_archive(BLOCKS))))
    assert [(d.collection, d.decode()["key"]) for d in docs] == [
        ("Apache", "A-1"),
        ("Apache", "A-2"),
        ("Spring", "S-1"),
        ("Apache", "A-3"),
    ]
    assert {d.db for d in docs} == {"JiraReposAnon"}


def test_include_filter_skips_other_collections() -> None:
    docs = iter_archive(io.BytesIO(build_archive(BLOCKS)), include=lambda db, c: c == "Spring")
    assert [d.decode()["key"] for d in docs] == ["S-1"]


def test_reads_through_gzip() -> None:
    gz = gzip.compress(build_archive(BLOCKS))
    assert len(list(iter_archive(gzip.GzipFile(fileobj=io.BytesIO(gz))))) == 4


def test_bad_magic_raises() -> None:
    with pytest.raises(ArchiveFormatError, match="magic"):
        list(iter_archive(io.BytesIO(b"\x00\x00\x00\x00")))


def test_truncated_archive_raises() -> None:
    data = build_archive(BLOCKS)
    with pytest.raises(ArchiveFormatError):
        list(iter_archive(io.BytesIO(data[: len(data) // 2])))
