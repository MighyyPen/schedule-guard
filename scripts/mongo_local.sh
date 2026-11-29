#!/usr/bin/env bash
# Project-only MongoDB instance: start | stop | status.
#
# Runs separately from any system MongoDB (which other projects may use): its own data directory
# under $DATA_DIR/mongo (gitignored), port 27018, bound to 127.0.0.1 only (the IP allow-list),
# with authentication required (CLAUDE.md §11). Users are created by `make db-init`.
set -euo pipefail
DATA_DIR="${DATA_DIR:-data}"
DBPATH="$DATA_DIR/mongo/db"
LOG="$DATA_DIR/mongo/mongod.log"
PORT="${SG_MONGO_PORT:-27018}"

running() { pgrep -f "mongod .*--port $PORT" >/dev/null; }

case "${1:-}" in
  start)
    if running; then echo "mongod already running on 127.0.0.1:$PORT"; exit 0; fi
    mkdir -p "$DBPATH"
    # --fork is unsupported on macOS, so background it and wait for the port to accept connections.
    nohup mongod --dbpath "$DBPATH" --port "$PORT" --bind_ip 127.0.0.1 --auth \
      --wiredTigerCacheSizeGB 1 --logpath "$LOG" --logappend >/dev/null 2>&1 &
    for _ in $(seq 1 30); do
      if nc -z 127.0.0.1 "$PORT" 2>/dev/null; then
        echo "mongod started on 127.0.0.1:$PORT (data: $DBPATH)"; exit 0
      fi
      running || { echo "mongod exited; see $LOG" >&2; exit 1; }
      sleep 1
    done
    echo "mongod did not accept connections within 30 s; see $LOG" >&2; exit 1
    ;;
  stop)
    if ! running; then echo "mongod not running on port $PORT"; exit 0; fi
    pkill -INT -f "mongod .*--port $PORT"
    while running; do sleep 1; done
    echo "mongod stopped"
    ;;
  status)
    if running; then echo "running on 127.0.0.1:$PORT"; else echo "not running"; exit 1; fi
    ;;
  *)
    echo "usage: $0 start|stop|status" >&2; exit 2
    ;;
esac
