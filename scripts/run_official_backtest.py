"""Run the walk-forward swing backtest against official NSE/BSE UDiFF archives."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Direct script execution puts scripts/ first on sys.path; add repository root.
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from exchange_bhavcopy import load_exchange_history
from walk_forward_backtest import walk_forward_swing_backtest


def summarize_source_history_metadata(history):
    """Measure exchange metadata coverage across every normalized history row."""
    exchanges = {}
    totals = {"rows": 0, "securities": len(history)}
    fields = {"InstrumentType": "instrument_type", "Series": "series", "ISIN": "isin"}

    for security, frame in history.items():
        exchange = str(security).split(":", 1)[0].upper()
        bucket = exchanges.setdefault(exchange, {
            "rows": 0, "securities": 0,
            **{f"with_{label}": 0 for label in fields.values()},
        })
        bucket["securities"] += 1
        for field, label in fields.items():
            if field not in frame.columns:
                continue
            values = frame[field].fillna("").astype(str).str.strip()
            bucket[f"with_{label}"] += int(values.ne("").sum())
        bucket["rows"] += len(frame)

    for bucket in exchanges.values():
        for label in fields.values():
            key = f"with_{label}"
            bucket[f"{label}_pct"] = (
                round(bucket[key] / bucket["rows"] * 100, 2)
                if bucket["rows"] else None
            )
        totals["rows"] += bucket["rows"]
        for label in fields.values():
            key = f"with_{label}"
            totals[key] = totals.get(key, 0) + bucket[key]

    for label in fields.values():
        key = f"with_{label}"
        totals[f"{label}_pct"] = (
            round(totals[key] / totals["rows"] * 100, 2)
            if totals["rows"] else None
        )

    return {"scope": "all_normalized_history_rows_not_only_traded_signals",
            "totals": totals, "by_exchange": exchanges}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--lookback-calendar-days", type=int, default=365)
    parser.add_argument("--minimum-sessions", type=int, default=160)
    parser.add_argument("--max-holding-sessions", type=int, default=5)
    parser.add_argument("--output", default="backtest_results.json")
    args = parser.parse_args()

    history = load_exchange_history(
        lookback_calendar_days=args.lookback_calendar_days,
        minimum_sessions=args.minimum_sessions,
    )
    result = walk_forward_swing_backtest(
        history, max_holding_sessions=args.max_holding_sessions
    )
    result["data_source"] = "NSE+BSE official UDiFF bhavcopy"
    result["lookback_calendar_days"] = args.lookback_calendar_days
    result["minimum_sessions_per_exchange"] = args.minimum_sessions
    result["securities_with_history"] = len(history)
    result["source_history_metadata_coverage"] = summarize_source_history_metadata(history)
    Path(args.output).write_text(
        json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    summary = {key: value for key, value in result.items() if key != "trades"}
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
