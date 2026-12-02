#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

PYTHON_BIN=""
for candidate in python3.13 python3; do
  if command -v "$candidate" >/dev/null 2>&1; then
    PYTHON_BIN="$candidate"
    break
  fi
done

if [[ -z "$PYTHON_BIN" ]]; then
  echo "Python 3 is required. Install Python 3.13 from https://www.python.org/downloads/macos/"
  exit 1
fi

"$PYTHON_BIN" - <<'PY'
import sys
if sys.version_info < (3, 11) or sys.version_info >= (3, 14):
    raise SystemExit("Use Python 3.11, 3.12, or 3.13. Python 3.13 is recommended.")
print("Using Python", sys.version.split()[0])
PY

if [[ ! -d .venv ]]; then
  "$PYTHON_BIN" -m venv .venv
fi

.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt

echo
echo "Starting TraderPrp locally. Keep this Terminal window open."
echo "Open http://localhost:8501 in your browser."
exec .venv/bin/streamlit run app.py --server.headless true
