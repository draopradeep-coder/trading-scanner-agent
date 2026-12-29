import unittest

from scripts.analyze_backtest_report import build_diagnostics


class BacktestDiagnosticsTests(unittest.TestCase):
    def test_reports_overall_and_gap_adjusted_summary(self):
        report = {
            "data_source": "NSE+BSE official UDiFF bhavcopy",
            "source_history_metadata_coverage": {
                "scope": "all_normalized_history_rows_not_only_traded_signals",
                "totals": {"rows": 100, "with_isin": 95, "isin_pct": 95.0},
                "by_exchange": {},
            },
            "trades": [
                {"r_multiple": 2.0, "signal_score": 65, "exit_reason": "2R target",
                 "signal_date": "2026-01-02", "entry": 100.0, "stop": 98.0,
                 "entry_gap_pct": 0.5, "exit_open_gap_pct": 1.0,
                 "instrument_type": "STK", "series": "EQ", "isin": "INE002A01018",
                 "exchange": "NSE", "security": "NSE:RELIANCE"},
                {"r_multiple": -1.5, "signal_score": 40, "exit_reason": "gap through stop",
                 "signal_date": "2026-01-03", "entry": 100.0, "stop": 98.0,
                 "entry_gap_pct": -24.0, "exit_open_gap_pct": -2.0,
                 "instrument_type": "DEBT", "series": "GB", "isin": "",
                 "exchange": "BSE", "security": "BSE:500001"},
            ],
        }
        result = build_diagnostics(report)
        self.assertEqual(result["overall"]["trade_count"], 2)
        self.assertEqual(result["overall"]["total_r"], 0.5)
        self.assertEqual(
            result["gap_exit_sensitivity_only_not_a_realistic_result"]["trade_count"], 1
        )
        self.assertEqual(
            result["trades_with_large_overnight_gap_for_manual_review"]["count"], 1
        )
        self.assertEqual(result["by_exit_reason"]["2R target"]["trade_count"], 1)
        self.assertEqual(result["by_official_instrument_type"]["STK"]["trade_count"], 1)
        self.assertEqual(result["by_official_instrument_type"]["DEBT"]["trade_count"], 1)
        self.assertEqual(result["by_exchange_and_series"]["NSE:EQ"]["trade_count"], 1)
        self.assertEqual(result["by_exchange_and_instrument_type"]["BSE:DEBT"]["trade_count"], 1)
        self.assertEqual(
            result["source_history_metadata_coverage"]["totals"]["rows"], 100
        )
        coverage = result["official_metadata_coverage"]
        self.assertEqual(coverage["with_instrument_type"], 2)
        self.assertEqual(coverage["with_series"], 2)
        self.assertEqual(coverage["with_isin"], 1)
        self.assertEqual(coverage["all_three_pct"], 50.0)

    def test_empty_report_is_safe(self):
        result = build_diagnostics({"trades": []})
        self.assertEqual(result["overall"]["trade_count"], 0)
        self.assertIsNone(result["overall"]["average_r"])
        self.assertEqual(result["extreme_r_examples_abs_over_5"], [])
        self.assertIsNone(result["official_metadata_coverage"]["all_three_pct"])


if __name__ == "__main__":
    unittest.main()
