# TraderPrp Testing Checklist

## Before testing
- Allow the current full-universe scan to finish before merging or deploying this branch. Scanner progress and paper-journal data are currently app-local and may reset on a Streamlit Cloud restart or redeployment.
- Export the scan status CSV and paper journal JSON as backups from Automatic Scanner.

## Navigation smoke test
- Open Home, Stock Universe, Automatic Scanner, Market Breadth, Sector Rotation, Excel Dashboard, and Historical Backtest.
- Confirm Tools contains Intraday Analyzer and Trade Monitor.

## Automatic Scanner
- Confirm universe count and saved progress.
- Confirm Scan Next 1000, Scan All Remaining, Retry Failed, and Start Fresh labels render cleanly.
- Confirm a small next batch resumes from saved progress.
- Confirm failed-stock retry does not erase successful records.
- Export scan status CSV and position-plan CSV.
- Check that bearish/sideways market filters behave as labelled.

## Intraday Analyzer
- Upload a valid intraday OHLCV CSV with at least 30 usable bars.
- Confirm invalid/missing columns and insufficient bars show a readable error.
- Confirm the page clearly states that it uses uploaded data only, not a live feed.

## Trade Monitor
- Add a sample cash-equity trade and evaluate its manually entered LTP.
- Test an LTP below stop, between entry and target, and above each target.
- Confirm snapshots can be exported and cleared.
- Confirm the page does not imply live quotes or order placement.

## Known limitations to validate separately
- Intraday Analyzer requires a user-uploaded CSV.
- Trade Monitor uses manually entered LTP and session-only snapshots.
- Scanner progress and paper journal currently use app-local storage; persistent database storage is still needed for durable cloud operation.
- Scanner scores are indicator-confluence scores, not win probabilities or financial advice.
