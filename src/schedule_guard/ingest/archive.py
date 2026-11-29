"""Stream documents out of a gzipped ``mongodump --archive`` without restoring it.

The Public Jira Dataset ships as a ~5.9 GB ``mongodump --gzip --archive`` file that expands to
~60 GB inside MongoDB. Streaming it lets us measure every project (stage 1) and import only the
selected ones (stage 2) without the disk space for a full restore.

Archive layout (mongo-tools ``archive`` package):

1. int32 magic number ``0x8199e26d`` (little-endian).
2. A header BSON document, then one metadata BSON document per collection, then the
   terminator ``0xFFFFFFFF``.
3. The body: repeated blocks of ``namespace header`` BSON (``db``, ``collection``, ``EOF``,
   ``CRC``) followed by zero or more BSON documents and a terminator. Blocks of different
   collections may interleave; a header with ``EOF: true`` closes that collection.
"""

from __future__ import annotations

import gzip
import struct
import zipfile
import zlib
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

import bson

MAGIC = 0x8199E26D
TERMINATOR = 0xFFFFFFFF


class ArchiveFormatError(ValueError):
    """Raised when the byte stream is not a valid mongodump archive."""


@dataclass(frozen=True)
class ArchiveDoc:
    """One document from the archive, with the collection it belongs to."""

    db: str
    collection: str
    raw: bytes

    def decode(self) -> dict:
        """Decode the raw BSON into a Python dict."""
        return bson.decode(self.raw)


def _read_exact(stream: BinaryIO, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        chunk = stream.read(n - len(buf))
        if not chunk:
            raise ArchiveFormatError(f"unexpected end of archive (wanted {n} bytes)")
        buf += chunk
    return bytes(buf)


def _read_bson_or_terminator(stream: BinaryIO) -> bytes | None:
    """Read one BSON document, or return None at a terminator; raise at a bad length."""
    head = stream.read(4)
    if not head:
        raise EOFError
    if len(head) < 4:
        head += _read_exact(stream, 4 - len(head))
    (length,) = struct.unpack("<I", head)
    if length == TERMINATOR:
        return None
    if length < 5:
        raise ArchiveFormatError(f"invalid BSON length {length}")
    return head + _read_exact(stream, length - 4)


def iter_archive(
    stream: BinaryIO, include: Callable[[str, str], bool] | None = None
) -> Iterator[ArchiveDoc]:
    """Yield every document in an *uncompressed* archive stream, in archive order.

    Args:
        stream: binary stream positioned at the archive's magic number.
        include: optional ``(db, collection) -> bool`` filter; documents of excluded
            collections are skipped without being decoded.
    """
    (magic,) = struct.unpack("<I", _read_exact(stream, 4))
    if magic != MAGIC:
        raise ArchiveFormatError(f"bad magic number {magic:#x}")

    # Prelude: header + collection metadata, ended by a terminator.
    while _read_bson_or_terminator(stream) is not None:
        pass

    while True:
        try:
            header_raw = _read_bson_or_terminator(stream)
        except EOFError:
            return
        if header_raw is None:  # stray terminator between blocks
            continue
        header = bson.decode(header_raw)
        db, coll = header.get("db", ""), header.get("collection", "")
        wanted = include is None or include(db, coll)
        while True:
            raw = _read_bson_or_terminator(stream)
            if raw is None:
                break
            if wanted and not header.get("EOF", False):
                yield ArchiveDoc(db, coll, raw)


def open_gzip_archive(path: Path) -> BinaryIO:
    """Open a ``mongodump --gzip --archive`` file as an uncompressed stream."""
    return gzip.open(path, "rb")  # type: ignore[return-value]


class _InflateStream:
    """Minimal file-like reader that raw-inflates a deflated zip member from its offset.

    Unlike ``zipfile.ZipFile.open`` this does not need the zip's central directory, so it
    also works on a partially downloaded zip (useful for inspecting the first records).
    """

    def __init__(self, fp: BinaryIO, compressed_size: int | None):
        self._fp = fp
        self._left = compressed_size
        self._z = zlib.decompressobj(-15)
        self._buf = b""

    def read(self, n: int = -1) -> bytes:
        while n < 0 or len(self._buf) < n:
            want = 1 << 20 if self._left is None else min(1 << 20, self._left)
            chunk = self._fp.read(want) if want else b""
            if not chunk:
                self._buf += self._z.flush()
                break
            if self._left is not None:
                self._left -= len(chunk)
            self._buf += self._z.decompress(chunk)
        out, self._buf = (self._buf, b"") if n < 0 else (self._buf[:n], self._buf[n:])
        return out


def open_archive_in_zip(zip_path: Path, member: str, *, partial: bool = False) -> BinaryIO:
    """Open ``member`` (a gzipped mongodump archive) inside ``zip_path`` as an uncompressed stream.

    With ``partial=True`` the zip's central directory is not read, so a download still in
    progress can be inspected; ``member`` must then be the first deflated entry that matches.
    """
    if not partial:
        zf = zipfile.ZipFile(zip_path)
        return gzip.GzipFile(fileobj=zf.open(member))  # type: ignore[return-value]

    fp = open(zip_path, "rb")  # noqa: SIM115 - returned stream owns the handle
    data = fp.read(1 << 22)
    pos = data.find(b"PK\x03\x04" + b"", 0)
    while pos != -1:
        name_len, extra_len = struct.unpack("<HH", data[pos + 26 : pos + 30])
        name = data[pos + 30 : pos + 30 + name_len].decode("utf-8", "replace")
        if name == member:
            fp.seek(pos + 30 + name_len + extra_len)
            return gzip.GzipFile(fileobj=_InflateStream(fp, None))  # type: ignore[arg-type]
        pos = data.find(b"PK\x03\x04", pos + 4)
    raise ArchiveFormatError(f"{member!r} not found in the first 4 MB of {zip_path}")
