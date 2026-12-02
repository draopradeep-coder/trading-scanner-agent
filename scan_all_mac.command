#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ ! -x .venv/bin/python ]]; then
  echo "Local environment not found. Run: bash start_mac.command"
  exit 1
fi
exec .venv/bin/python scan_all_mac.py "$@"
