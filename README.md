# TraderPrp Trading Scanner Agent

Streamlit dashboard for NSE/BSE cash-equity research.

## One-time setup and launch on Mac

1. Install Git and Python 3.13. If Homebrew is installed:

   ```bash
   brew install git python@3.13
   ```

2. In Terminal, run these commands once:

   ```bash
   git clone https://github.com/draopradeep-coder/trading-scanner-agent.git
   cd trading-scanner-agent
   bash start_mac.command
   ```

   The launcher creates a private Python environment, installs the app requirements,
   and starts the local dashboard. Open http://localhost:8501 in your browser.
   Keep the Terminal window open while the dashboard is running.

## Run the full scan locally (recommended for long scans)

For a continuous full-universe scan without repeatedly pressing buttons in Streamlit,
open a second Terminal window, enter the project folder, and run:

```bash
.venv/bin/python scan_all_mac.py
```

Optional controls:

```bash
.venv/bin/python scan_all_mac.py --batch-size 200 --workers 6 --retry-rounds 2
```

The scanner saves each completed stock to `scanner_progress.json`. If interrupted,
run the same command again; it resumes stocks not yet scanned and keeps successful
results. Do not run the CLI scanner and the Streamlit scanner simultaneously because
both use the same progress file.

## Progress and freshness

- A scan checkpoint is retained across midnight and across app restarts when the same
  universe is loaded. It is not reset just because the calendar date changes.
- Preserving results does not make old quotes current. Check the checkpoint timestamp
  and run a fresh scan for a new trading session when appropriate.
- Keep `scanner_progress.json` to resume. It is intentionally excluded from Git.
- Yahoo Finance daily history and exchange master downloads require internet access.
  Provider throttling, unavailable listings, and insufficient price history can leave
  some stocks failed. Failed rows are reported separately from successfully analyzed
  rows; the scanner must not describe them as covered.
- The scanner is a research tool, not an order execution system or a guarantee of returns.
