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
    by_instrument_type = defaultdict(list)
    by_series = defaultdict(list)
    by_exchange_instrument_type = defaultdict(list)
    by_exchange_series = defaultdict(list)
    metadata_coverage = {
        "trades": len(trades),
        "with_instrument_type": 0,
        "with_series": 0,
        "with_isin": 0,
        "with_all_three": 0,
    }
    risk_pct = []
    for trade in trades:
        by_score[str(trade.get("signal_score", "unknown"))].append(trade)
        by_exit[str(trade.get("exit_reason", "unknown"))].append(trade)
        by_month[str(trade.get("signal_date", "unknown"))[:7]].append(trade)
        instrument_type = str(trade.get("instrument_type") or "").strip().upper()
        series = str(trade.get("series") or "").strip().upper()
        isin = str(trade.get("isin") or "").strip().upper()
        exchange = str(trade.get("exchange") or str(trade.get("security", "")).split(":", 1)[0] or "unknown").upper()
        by_instrument_type[instrument_type or "unknown"].append(trade)
        by_series[series or "unknown"].append(trade)
        by_exchange_instrument_type[f"{exchange}:{instrument_type or 'unknown'}"].append(trade)
        by_exchange_series[f"{exchange}:{series or 'unknown'}"].append(trade)
        metadata_coverage["with_instrument_type"] += bool(instrument_type)
        metadata_coverage["with_series"] += bool(series)
        metadata_coverage["with_isin"] += bool(isin)
        metadata_coverage["with_all_three"] += bool(instrument_type and series and isin)
        entry = float(trade.get("entry") or 0)
        stop = float(trade.get("stop") or 0)
        if entry > 0 and stop > 0:
            risk_pct.append((entry - stop) / entry * 100)

    # A large overnight price jump may be a genuine market gap or an unadjusted
    # corporate action. Flag it for review; never silently delete it from results.
    suspicious_gap = [
        trade for trade in trades
        if abs(float(trade.get("entry_gap_pct") or 0)) >= 20
        or abs(float(trade.get("exit_open_gap_pct") or 0)) >= 20
    ]
    no_gap_exit_sensitivity = [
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
        "gap_exit_sensitivity_only_not_a_realistic_result": summarize(no_gap_exit_sensitivity),
        "overnight_gap_flag_threshold_pct": 20,
        "trades_with_large_overnight_gap_for_manual_review": {
            "count": len(suspicious_gap),
            "summary": summarize(suspicious_gap),
            "examples": sorted(
                suspicious_gap,
                key=lambda item: abs(float(item.get("r_multiple", 0))),
                reverse=True,
            )[:50],
        },
        "by_signal_score": {key: summarize(value) for key, value in sorted(by_score.items())},
        "by_exit_reason": {key: summarize(value) for key, value in sorted(by_exit.items())},
        "by_signal_month": {key: summarize(value) for key, value in sorted(by_month.items())},
        "source_history_metadata_coverage": report.get("source_history_metadata_coverage"),
        "official_metadata_coverage": {
            **metadata_coverage,
            "instrument_type_pct": round(metadata_coverage["with_instrument_type"] / len(trades) * 100, 2) if trades else None,
            "series_pct": round(metadata_coverage["with_series"] / len(trades) * 100, 2) if trades else None,
            "isin_pct": round(metadata_coverage["with_isin"] / len(trades) * 100, 2) if trades else None,
            "all_three_pct": round(metadata_coverage["with_all_three"] / len(trades) * 100, 2) if trades else None,
        },
        "by_official_instrument_type": {
            key: summarize(value) for key, value in sorted(by_instrument_type.items())
        },
        "by_exchange_and_instrument_type": {
            key: summarize(value) for key, value in sorted(by_exchange_instrument_type.items())
        },
        "by_exchange_and_series": {
            key: summarize(value) for key, value in sorted(by_exchange_series.items())
        },
        "risk_pct_of_entry_quantiles": quantiles,
        "extreme_r_examples_abs_over_5": [
            trade for trade in outliers
            if abs(float(trade.get("r_multiple", 0))) > 5
        ][:30],
        "limitations": [
            "Gross returns; transaction costs, taxes, spread and market impact are excluded.",
            "Each security is simulated independently; this is not a portfolio-capital backtest.",
            "Official bhavcopy OHLCV is not corporate-action adjusted by this research script.",
            "Instrument type and series are reported from exchange rows; unknown metadata is not silently classified as equity.",
            "Source-history metadata coverage counts every normalized history row; trade metadata coverage counts only simulated trades.",
            "Large overnight gaps (absolute 20% or more) are flagged, not assumed to be corporate actions.",
            "The no-gap-exit figure is sensitivity analysis only and is not a realistic tradable result.",
            "Extreme R outliers and large overnight gaps require manual data-quality and corporate-action review.",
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
        "gap_exit_sensitivity_only": diagnostics["gap_exit_sensitivity_only_not_a_realistic_result"],
        "large_overnight_gap_count": diagnostics["trades_with_large_overnight_gap_for_manual_review"]["count"],
        "extreme_outlier_examples": len(diagnostics["extreme_r_examples_abs_over_5"]),
        "official_metadata_coverage": diagnostics["official_metadata_coverage"],
    }, indent=2))


if __name__ == "__main__":
    main()
