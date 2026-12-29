import unittest
import pandas as pd

from walk_forward_backtest import _simulate_exit
from trading_intelligence import enrich_research, market_regime


class TradingIntelligenceTests(unittest.TestCase):
    def test_market_regime_labels(self):
        self.assertEqual(market_regime("Positive"), "Positive breadth")
        self.assertEqual(market_regime("Negative"), "Negative breadth")
        self.assertEqual(market_regime("Mixed"), "Mixed breadth")
        self.assertEqual(market_regime("—"), "Unclassified")

    def test_stronger_setup_scores_higher(self):
        rows = [
            {"Trend": "UP", "Breakout": True, "Volume ratio": 2.0,
             "RSI": 58, "Risk/reward": 2.0, "Price": 105,
             "_SMA20": 100, "Change %": 3.0},
            {"Trend": "NOT CONFIRMED", "Breakout": False, "Volume ratio": 0.7,
             "RSI": 43, "Risk/reward": 0.8, "Price": 98,
             "_SMA20": 100, "Change %": -1.0},
        ]
        enriched = enrich_research(rows, "Positive")
        self.assertGreater(enriched[0]["Research score"], enriched[1]["Research score"])
        self.assertEqual(enriched[0]["Research stars"], 5)
        self.assertIn("Breakout confirmation", enriched[0]["Entry research"])

    def test_score_is_not_presented_as_probability(self):
        row = {"Trend": "UP", "Breakout": True, "Volume ratio": 1.5,
               "RSI": 60, "Risk/reward": 2, "Price": 101,
               "_SMA20": 100, "Change %": 1}
        result = enrich_research([row], "Mixed")[0]
        self.assertIn("not win probability", result["Research basis"])
        self.assertIn("correlations are not present", result["Research limitations"])
        self.assertNotIn("Research score", row)  # input is not mutated

    def test_relative_strength_uses_full_universe_reference(self):
        candidate = {
            "Trend": "UP", "Breakout": True, "Volume ratio": 2.0,
            "RSI": 58, "Risk/reward": 2.0, "Price": 105,
            "_SMA20": 100, "Change %": 4.0,
        }
        result = enrich_research(
            [candidate], "Positive", universe_median_change=1.5
        )[0]
        self.assertEqual(result["Relative strength vs universe"], 2.5)

    def test_backtest_resolves_same_bar_stop_and_target_conservatively(self):
        bars = pd.DataFrame([{
            "Open": 100.0, "High": 105.0, "Low": 97.0, "Close": 101.0
        }])
        result = _simulate_exit(bars, 0, 100.0, 98.0, 104.0, 1)
        self.assertEqual(result, (0, 98.0, "stop (stop-first ambiguity rule)"))

    def test_backtest_uses_target_when_stop_is_not_touched(self):
        bars = pd.DataFrame([{
            "Open": 100.0, "High": 105.0, "Low": 99.0, "Close": 103.0
        }])
        result = _simulate_exit(bars, 0, 100.0, 98.0, 104.0, 1)
        self.assertEqual(result, (0, 104.0, "2R target"))

    def test_backtest_prices_later_gap_at_open(self):
        bars = pd.DataFrame([
            {"Open": 100.0, "High": 101.0, "Low": 99.0, "Close": 100.0},
            {"Open": 95.0, "High": 99.0, "Low": 94.0, "Close": 97.0},
        ])
        result = _simulate_exit(bars, 0, 100.0, 98.0, 104.0, 2)
        self.assertEqual(result, (1, 95.0, "gap through stop"))

    def test_backtest_entry_day_stop_is_a_stop_after_valid_entry(self):
        bars = pd.DataFrame([{
            "Open": 100.0, "High": 101.0, "Low": 97.0, "Close": 98.0
        }])
        result = _simulate_exit(bars, 0, 100.0, 98.0, 104.0, 1)
        self.assertEqual(result, (0, 98.0, "stop (stop-first ambiguity rule)"))

    def test_missing_fields_are_safe(self):
        result = enrich_research([{}])[0]
        self.assertGreaterEqual(result["Research score"], 0)
        self.assertLessEqual(result["Research score"], 100)


if __name__ == "__main__":
    unittest.main()
