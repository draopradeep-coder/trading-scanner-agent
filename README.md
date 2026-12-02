# TraderPrp Trading Scanner Agent

Streamlit dashboard for NSE/BSE cash-equity research.

## One-time setup and launch on Mac

1. Install Git and Python 3.13. If Homebrew is installed:

   ```bash
   brew install git python@3.13
   ```

2. In Terminal, run these commands:

   ```bash
   git clone https://github.com/draopradeep-coder/trading-scanner-agent.git
   cd trading-scanner-agent
   bash start_mac.command
   ```

   The launcher creates a private Python environment, installs dependencies,
   starts the full NSE/BSE scan in the background, and opens the local dashboard.
   Open http://localhost:8501 in your browser. Keep the Mac awake and keep the
   Terminal window open while you use the dashboard.

## Full scan and resume

- The full-universe scan starts automatically when you run `bash start_mac.command`.
- The scanner runs independently of Streamlit reruns and saves each completed stock
  to `scanner_progress.json`.
- Progress and failures are written to `local_scan.log`. You can inspect this file
  in the project folder.
- If the scan stops or the Mac restarts, run `bash scan_all_mac.command` from the
  project folder to resume. It skips successfully analyzed stocks.
- Do not run two scanner processes at once. The Mac launcher checks for an existing
  local worker before starting another one.

Optional scan controls:

```bash
bash scan_all_mac.command --batch-size 200 --workers 6 --retry-rounds 2
```

## Progress and freshness

- A scan checkpoint is retained across midnight and app restarts when the same
  universe is loaded. It is not reset just because the calendar date changes.
- Preserving results does not make old quotes current. Check the checkpoint timestamp
  and run a fresh scan for a new trading session when appropriate.
- Keep `scanner_progress.json` to resume. It is intentionally excluded from Git.
- Yahoo Finance daily history and exchange master downloads require internet access.
  Provider throttling, unavailable listings, and insufficient price history can leave
  some stocks failed. Failed rows are reported separately from successfully analyzed
  rows; they must not be counted as covered.
- The scanner is a research tool, not an order execution system or a guarantee of returns.
