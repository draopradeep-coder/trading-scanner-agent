import unittest

import pandas as pd

from scripts.run_official_backtest import summarize_source_history_metadata


class SourceHistoryMetadataTests(unittest.TestCase):
    def test_counts_every_row_and_keeps_exchange_coverage_separate(self):
        history = {
            "NSE:AAA": pd.DataFrame({
                "InstrumentType": ["STK", ""],
                "Series": ["EQ", "EQ"],
                "ISIN": ["INE000A01000", ""],
            }),
            "BSE:500001": pd.DataFrame({
                "InstrumentType": ["DEBT"],
                "Series": ["GB"],
                "ISIN": ["INE000B01000"],
            }),
        }
        result = summarize_source_history_metadata(history)
        self.assertEqual(
            result["scope"], "all_normalized_history_rows_not_only_traded_signals"
        )
        self.assertEqual(result["totals"]["rows"], 3)
        self.assertEqual(result["totals"]["securities"], 2)
        self.assertEqual(result["totals"]["with_instrument_type"], 2)
        self.assertEqual(result["totals"]["with_series"], 3)
        self.assertEqual(result["totals"]["with_isin"], 2)
        self.assertEqual(result["by_exchange"]["NSE"]["instrument_type_pct"], 50.0)
        self.assertEqual(result["by_exchange"]["BSE"]["isin_pct"], 100.0)

    def test_missing_metadata_columns_count_as_missing_not_as_values(self):
        history = {
            "NSE:AAA": pd.DataFrame({"Close": [10.0, 11.0]}),
        }
        result = summarize_source_history_metadata(history)
        self.assertEqual(result["totals"]["with_isin"], 0)
        self.assertEqual(result["totals"]["isin_pct"], 0.0)


if __name__ == "__main__":
    unittest.main()
