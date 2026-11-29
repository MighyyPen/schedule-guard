#!/usr/bin/env bash
# Resumable download of the Public Jira Dataset into data/raw/.
# curl's own --retry restarts from the original offset (it overwrote a partial file once), so
# each attempt is a fresh `curl -C -` that resumes from the current file size.
set -u
URL="https://zenodo.org/records/15719919/files/2025-06-23%20ThePublicJiraDataset.zip?download=1"
OUT="${DATA_DIR:-data}/raw/ThePublicJiraDataset-2025-06-23.zip"
SIZE=5813135238
mkdir -p "$(dirname "$OUT")"
for attempt in $(seq 1 500); do
  have=$(stat -f%z "$OUT" 2>/dev/null || stat -c%s "$OUT" 2>/dev/null || echo 0)
  [ "$have" -ge "$SIZE" ] && { echo "complete: $have bytes"; exit 0; }
  echo "attempt $attempt: resuming at $have bytes"
  curl -sS -L -C - --speed-limit 1000 --speed-time 60 -o "$OUT" "$URL" || sleep 5
done
echo "gave up after 500 attempts" >&2; exit 1
