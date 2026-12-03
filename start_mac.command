#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

# Make project-root modules importable from scripts/ and other subdirectories.
export PYTHONPATH="$PWD${PYTHONPATH:+:$PYTHONPATH}"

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

echo "Verifying official NSE and BSE bhavcopy feeds before starting the scanner..."
.venv/bin/python scripts/verify_official_sources.py

# Start one resumable full-universe scan in the background. Avoid launching
# a duplicate worker if this launcher is run again while the scan is active.
SCAN_PID=""
if [[ -f local_scan.pid ]]; then
  SCAN_PID="$(cat local_scan.pid 2>/dev/null || true)"
fi
if [[ -n "$SCAN_PID" ]] && kill -0 "$SCAN_PID" 2>/dev/null \
  && ps -p "$SCAN_PID" -o command= | grep -q "scan_all_mac.py"; then
  echo "Local scanner is already running (PID $SCAN_PID)."
else
  rm -f local_scan.pid
  if command -v caffeinate >/dev/null 2>&1; then
    nohup caffeinate -dimsu .venv/bin/python scan_all_mac.py > local_scan.log 2>&1 &
  else
    nohup .venv/bin/python scan_all_mac.py > local_scan.log 2>&1 &
  fi
  echo $! > local_scan.pid
  echo "Started full NSE/BSE scan in background (PID $(cat local_scan.pid))."
  echo "Scanner log: local_scan.log"
fi

echo
echo "Starting TraderPrp locally. Keep this Terminal window open."
echo "Open http://localhost:8501 in your browser."
echo "The full-universe scanner is running independently in the background."
exec .venv/bin/streamlit run app.py --server.headless true
