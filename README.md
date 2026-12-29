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

## Verify official exchange feeds first

After pulling the latest code and installing requirements, run this preflight
before starting the full scan:

```bash
.venv/bin/python scripts/verify_official_sources.py
```

It checks the latest available official NSE and BSE UDiFF bhavcopy files and
verifies that their security identifiers match the loaded exchange universe.
Do not start the full scan unless both exchanges pass.

## Full scan and resume

- The full-universe scan starts automatically when you run `bash start_mac.command`.
- The scanner runs independently of Streamlit reruns, downloads exchange-wide official
  daily archives once, and saves each completed stock to `scanner_progress.json`.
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
- Scanner price history comes from official NSE CM-UDiFF and BSE CM-UDiFF
  exchange-wide daily bhavcopy files. The scanner does not use Yahoo Finance or
  make one price request per stock.
- The first official-history build downloads recent exchange-wide daily archives
  (at least 58 trading dates per exchange) and caches them in .market_data_cache.
  Subsequent runs reuse the cached archives and fetch only missing dates.
- Stocks absent from the official archives or with fewer than 55 valid daily
  observations remain failed; they are never silently substituted with another
  data provider. Failed rows are reported separately from successfully analyzed
  rows and must not be counted as covered.
- The dashboard's market regime uses official NSE Indices historical index data.
  Sector rotation also uses official NSE Indices. Sector classification for
  individual companies remains neutral/unknown until an official exchange sector
  master can be joined reliably for both exchanges.
- The five-year Historical Backtest page is temporarily paused: it previously depended on Yahoo per-stock history. It will return only after a validated multi-year official NSE/BSE archive pipeline is available.
- The scanner is a research tool, not an order execution system or a guarantee of returns.



## Official NSE/BSE walk-forward research backtest

The separate walk-forward research backtest uses only official NSE+BSE UDiFF
daily archives. It is manual-only and does not run during normal app deploys or
the scheduled full-universe scanner.

To run it against this research branch:

1. Open the repository's **Actions** tab.
2. Select **Official EOD Walk-Forward Backtest**.
3. Choose **Run workflow**, select branch
   `feature/research-intelligence-layer`, and retain the defaults initially
   (250 calendar days, 100 sessions per exchange, five-session maximum hold).
4. Open the completed run and download the
   `traderprp-official-eod-backtest` artifact.

The artifact contains:
- `backtest_results.json`: individual simulated trades and overall metrics.
- `backtest_diagnostics.json`: performance by score, exit reason and month;
  gap-risk flags; extreme-return examples; and official metadata coverage.

**Metadata coverage is reported twice:** source-history coverage counts every
normalized row downloaded from each exchange, while trade coverage counts only
simulated trades. Unknown or missing metadata is retained as unknown; it is not
assumed to be equity. Review source-history coverage before trusting instrument
type/series group comparisons.

The simulation enters at the next available session open after a completed
daily-close signal. It uses gross returns: brokerage, taxes, spread and market
impact are excluded. Same-bar stop/target ambiguity is resolved stop-first.
Daily bhavcopy is not corporate-action adjusted, and large overnight gaps and
extreme R outliers require manual review. The no-gap-exit metric is sensitivity
analysis only, not a realistic alternative result.

This backtest is research evidence, not a profitability claim or a live entry
signal. Do not use its results to enable production recommendations until the
data-quality review and out-of-sample validation are complete.

## Official NSE MCP research panel

The dashboard includes a separate **NSE MCP research** page that discovers tools
from NSE's two public Streamable HTTP endpoints:

- Bhavcopy: `https://mcp.nseindia.in/bhavcopy/cm/mcp` (end-of-day history and analytics)
- CM Market: `https://mcp.nseindia.in/cmmkt/mcp` (delayed market snapshots)

The panel discovers the currently available tools and their exact input schemas
before allowing a read-only query. It checks both MCP protocol errors and NSE's
soft errors embedded in successful responses. Results are timestamped and remain
separate from scanner scores and trade plans.

**Important:** NSE describes this service as informational/educational only,
not for real-time trading or investment advice. The delayed snapshot is not a
tick feed, and the Bhavcopy feed is end-of-day. Do not use this panel as an
entry trigger or as a substitute for independent market confirmation. Use is
subject to NSE's terms: <https://www.nseindia.in/nse-mcp>.

## Streamlit Community Cloud

Deploy from repository `draopradeep-coder/trading-scanner-agent`, branch `main`, entry point `app.py`. The configured runtime is Python 3.13. The Home page is intentionally lightweight; official NSE index history is fetched only when requested.

The cloud trade-plan pages read the verified official-source checkpoint from the `scanner-state` branch when no local checkpoint exists. This keeps the scan results available across Streamlit Cloud restarts. Trade Monitor paper trades remain instance-local; download its JSON backup before a redeploy or reset.

A fresh full-universe scan can be started by pushing a commit to `main` whose commit message contains `[launch-full-scan]`. The GitHub Actions worker uses official NSE/BSE daily bhavcopy price history and saves progress to `scanner-state`. Do not run a second full scan concurrently.
