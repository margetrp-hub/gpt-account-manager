#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

if command -v python3 >/dev/null 2>&1; then
  PY_BIN="python3"
elif command -v python >/dev/null 2>&1; then
  PY_BIN="python"
else
  echo "Python 3.10+ is required." >&2
  exit 1
fi

echo "Starting GPT Account Manager (Personal) at http://${MAIL_PICKUP_HOST:-127.0.0.1}:${MAIL_PICKUP_PORT:-8765}"
exec "$PY_BIN" server.py
