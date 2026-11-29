"""Pinned source of the Public Jira Dataset: URL, checksum, resumable download and metadata.

Montgomery, Lüders & Maalej (2022), *An Alternative Issue Tracking Dataset of Public Jira
Repositories*, MSR 2022. Zenodo record 15719919 (v7, 2025-06-23). Data licensed CC BY 4.0;
scripts MIT. See ``docs/decisions/0003-dataset-and-project-selection.md``.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.request
import zipfile
from pathlib import Path

ZENODO_RECORD = "15719919"
ZIP_URL = (
    "https://zenodo.org/records/15719919/files/2025-06-23%20ThePublicJiraDataset.zip?download=1"
)
ZIP_NAME = "ThePublicJiraDataset-2025-06-23.zip"
ZIP_MD5 = "02f85309d966092ea130ca0797aea795"
ZIP_SIZE = 5_813_135_238

ARCHIVE_MEMBER = "ThePublicJiraDataset/3. DataDump/mongodump-JiraReposAnon.archive"
FIELD_INFO_MEMBERS = (
    # Jan 2022 definitions first; May 2021 adds MariaDB and Mindville, which went offline.
    "ThePublicJiraDataset/0. DataDefinition/jira_field_information.json",
    "ThePublicJiraDataset/0. DataDefinition/May2021/jira_field_information_MAY_2021.json",
)


def raw_dir(data_dir: Path | None = None) -> Path:
    """Directory for raw downloads: ``$DATA_DIR/raw`` (default ``data/raw``)."""
    base = data_dir or Path(os.environ.get("DATA_DIR", "").strip() or "data")
    return base / "raw"


def md5sum(path: Path, chunk: int = 1 << 22) -> str:
    """MD5 of a file, streamed (the dataset is ~6 GB)."""
    h = hashlib.md5(usedforsecurity=False)
    with open(path, "rb") as f:
        while block := f.read(chunk):
            h.update(block)
    return h.hexdigest()


def download(
    dest: Path,
    url: str = ZIP_URL,
    expected_md5: str = ZIP_MD5,
    size: int = ZIP_SIZE,
    attempts: int = 500,
) -> Path:
    """Download ``url`` to ``dest``, resuming after every failure, then verify its MD5.

    Each attempt re-reads the current file size and asks for the remaining bytes, so a dropped
    connection never discards what was already received.

    Raises:
        ValueError: if the finished file's checksum does not match.
        RuntimeError: if the file is still incomplete after ``attempts`` tries.
    """
    dest.parent.mkdir(parents=True, exist_ok=True)
    for _ in range(attempts):
        have = dest.stat().st_size if dest.exists() else 0
        if have >= size:
            break
        req = urllib.request.Request(url, headers={"Range": f"bytes={have}-"} if have else {})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                mode = "ab" if have and r.status == 206 else "wb"  # 200 = Range ignored
                with open(dest, mode) as f:
                    while block := r.read(1 << 20):
                        f.write(block)
        except OSError:
            time.sleep(5)
    else:
        raise RuntimeError(f"{dest.name}: still incomplete after {attempts} attempts")
    actual = md5sum(dest)
    if actual != expected_md5:
        raise ValueError(f"{dest.name}: md5 {actual} != expected {expected_md5}")
    return dest


def load_field_information(zip_path: Path) -> dict[str, list[dict]]:
    """Per-repository Jira field definitions, merged across the Jan 2022 and May 2021 files."""
    merged: dict[str, list[dict]] = {}
    with zipfile.ZipFile(zip_path) as zf:
        for member in FIELD_INFO_MEMBERS:
            for repo, fields in json.loads(zf.read(member)).items():
                merged.setdefault(repo, fields)
    return merged
