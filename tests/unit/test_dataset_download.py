"""Unit tests for the resumable dataset download (no network: urlopen is faked)."""

import hashlib
import io
import urllib.request
from pathlib import Path

import pytest

from schedule_guard.ingest import dataset

PAYLOAD = b"0123456789" * 100


class _Resp(io.BytesIO):
    def __init__(self, data: bytes, status: int):
        super().__init__(data)
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _fake_server(monkeypatch: pytest.MonkeyPatch, *, honour_range: bool, fail_first: int = 0):
    calls: list[str | None] = []

    def urlopen(req: urllib.request.Request, timeout: int):
        rng = req.get_header("Range")
        calls.append(rng)
        if len(calls) <= fail_first:
            raise OSError("connection reset")
        if rng and honour_range:
            start = int(rng.split("=")[1].rstrip("-"))
            return _Resp(PAYLOAD[start:], 206)
        return _Resp(PAYLOAD, 200)

    monkeypatch.setattr(dataset.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(dataset.time, "sleep", lambda s: None)
    return calls


MD5 = hashlib.md5(PAYLOAD).hexdigest()


def test_resumes_from_existing_bytes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    dest = tmp_path / "f.zip"
    dest.write_bytes(PAYLOAD[:300])
    calls = _fake_server(monkeypatch, honour_range=True)
    dataset.download(dest, url="https://example.invalid/f.zip", expected_md5=MD5, size=len(PAYLOAD))
    assert dest.read_bytes() == PAYLOAD
    assert calls == ["bytes=300-"]


def test_retries_after_failure_without_losing_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dest = tmp_path / "f.zip"
    dest.write_bytes(PAYLOAD[:500])
    calls = _fake_server(monkeypatch, honour_range=True, fail_first=2)
    dataset.download(dest, url="https://example.invalid/f.zip", expected_md5=MD5, size=len(PAYLOAD))
    assert dest.read_bytes() == PAYLOAD
    assert calls == ["bytes=500-"] * 3  # every retry resumes from the same, intact offset


def test_server_ignoring_range_restarts_cleanly(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dest = tmp_path / "f.zip"
    dest.write_bytes(b"garbage")
    _fake_server(monkeypatch, honour_range=False)
    dataset.download(dest, url="https://example.invalid/f.zip", expected_md5=MD5, size=len(PAYLOAD))
    assert dest.read_bytes() == PAYLOAD  # not garbage + PAYLOAD


def test_checksum_mismatch_raises(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _fake_server(monkeypatch, honour_range=True)
    with pytest.raises(ValueError, match="md5"):
        dataset.download(
            tmp_path / "f.zip",
            url="https://example.invalid/f.zip",
            expected_md5="0" * 32,
            size=len(PAYLOAD),
        )
