# TraderPrp Trading Scanner Agent

Streamlit dashboard for NSE/BSE cash-equity research.

## Run locally on macOS (recommended for long scans)

1. Install Git and Python 3.13. If you use Homebrew:

   ```bash
   brew install git python@3.13
   ```

2. Clone the repository and enter its folder:

   ```bash
   git clone https://github.com/draopradeep-coder/trading-scanner-agent.git
   cd trading-scanner-agent
   ```

3. Create an isolated Python environment and install dependencies:

   ```bash
   python3.13 -m venv .venv
   source .venv/bin/activate
   python -m pip install --upgrade pip
   pip install -r requirements.txt
   ```

4. Start the local dashboard:

   ```bash
   streamlit run app.py
   ```

   Open the local address printed in Terminal (normally http://localhost:8501).

5. Keep the Terminal window open while scanning. Stop the app with Ctrl+C.
   Scanner progress is saved in `scanner_progress.json` in the project folder;
   keep that file to resume a scan after restarting the app.

## Important scan notes

- The scanner uses Yahoo Finance daily price history and needs an internet connection.
- A full-universe scan may take a long time and data-provider throttling can cause failures.
- The scanner checkpoint is retained across midnight and across app restarts when the
  same universe is loaded. This preserves work; it does not make older stock prices
  current. Review the scan timestamp and refresh the scan for a new trading session.
- Do not delete `scanner_progress.json` if you want to resume the saved scan.
- The scanner is a research tool, not an order execution system or a guarantee of returns.
