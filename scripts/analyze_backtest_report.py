"""Create transparent diagnostics for an official-EOD backtest report."""
from __future__ import annotations

import argparse
import json
import statistics
from collections import defaultdict
from pathlib import Path


def summarize(trades):
    values = [float(item["r_multiple"]) for item in trades]
    wins = [value for value in values if value > 0]
    losses = [value for value in values if value < 0]
    gross_loss = abs(sum(losses))
    return {
        "trade_count": len(values),
        "win_rate_pct": round(len(wins) / len(values) * 100, 2) if values else None,
        "average_r": round(statistics.mean(values), 4) if values else None,
        "median_r": round(statistics.median(values), 4) if values else None,
        "profit_factor": round(sum(wins) / gross_loss, 4) if gross_loss else None,
        "total_r": round(sum(values), 4),
    }


def build_diagnostics(report):
    trades = report.get("trades", [])
    by_score = defaultdict(list)
    by_exit = defaultdict(list)
    by_month = defaultdict(list)
    risk_pct = []
    for trade in trades:
        by_score[str(trade.get("signal_score", "unknown"))].append(trade)
        by_exit[str(trade.get("exit_reason", "unknown"))].append(trade)
        by_month[str(trade.get("signal_date", "unknown"))[:7]].append(trade)
        entry = float(trade.get("entry") or 0)
        stop = float(trade.get("stop") or 0)
        if entry > 0 and stop > 0:
            risk_pct.append((entry - stop) / entry * 100)

    no_gap = [
        trade for trade in trades
        if not str(trade.get("exit_reason", "")).startswith("gap through")
    ]
    outliers = sorted(
        trades, key=lambda item: abs(float(item.get("r_multiple", 0))), reverse=True
    )[:30]
    risk_pct.sort()
    quantiles = {}
    if risk_pct:
        for label, fraction in (("p01", 0.01), ("p05", 0.05), ("p50", 0.50),
                                ("p95", 0.95), ("p99", 0.99)):
            quantiles[label] = round(risk_pct[min(int((len(risk_pct) - 1) * fraction),
                                                    len(risk_pct) - 1)], 4)

    return {
        "source_summary": {
            key: report.get(key) for key in (
                "data_source", "lookback_calendar_days",
                "minimum_sessions_per_exchange", "securities_with_history",
                "costs_included", "lookahead_policy", "same_bar_policy",
            )
        },
        "overall": summarize(trades),
        "excluding_gap_exits": summarize(no_gap),
        "by_signal_score": {key: summarize(value) for key, value in sorted(by_score.items())},
        "by_exit_reason": {key: summarize(value) for key, value in sorted(by_exit.items())},
        "by_signal_month": {key: summarize(value) for key, value in sorted(by_month.items())},
        "risk_pct_of_entry_quantiles": quantiles,
        "extreme_r_examples_abs_over_5": [
            trade for trade in outliers
            if abs(float(trade.get("r_multiple", 0))) > 5
        ][:30],
        "limitations": [
            "Gross returns; transaction costs, taxes, spread and market impact are excluded.",
            "Each security is simulated independently; this is not a portfolio-capital backtest.",
            "Official bhavcopy OHLCV is not corporate-action adjusted by this research script.",
            "Extreme R outliers require manual data-quality and corporate-action review.",
        ],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default="backtest_results.json")
    parser.add_argument("--output", default="backtest_diagnostics.json")
    args = parser.parse_args()
    report = json.loads(Path(args.input).read_text(encoding="utf-8"))
    diagnostics = build_diagnostics(report)
    Path(args.output).write_text(
        json.dumps(diagnostics, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps({
        "overall": diagnostics["overall"],
        "excluding_gap_exits": diagnostics["excluding_gap_exits"],
        "extreme_outlier_examples": len(diagnostics["extreme_r_examples_abs_over_5"]),
    }, indent=2))


if __name__ == "__main__":
    main()
