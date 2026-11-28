import unittest
import pandas as pd
from backtest_engine import simulate_trade, summarize_backtest

def bars(rows): return pd.DataFrame(rows,columns=['Date','Open','High','Low','Close'])
class BacktestEngine(unittest.TestCase):
 def test_stop_precedes_target_same_day(self):
  r=simulate_trade('2026-01-01',100,95,[110,120,130],bars([['2026-01-02',100,111,94,100]]))
  self.assertEqual(r['status'],'STOP'); self.assertEqual(r['exit'],95)
 def test_gap_stop_fills_open(self):
  r=simulate_trade('2026-01-01',100,95,[110,120,130],bars([['2026-01-02',90,93,89,91]]))
  self.assertEqual(r['status'],'STOP_GAP'); self.assertEqual(r['exit'],90)
 def test_gap_target_fills_open(self):
  r=simulate_trade('2026-01-01',100,95,[110,120,130],bars([['2026-01-02',112,115,111,114]]))
  self.assertEqual(r['status'],'TARGET_1'); self.assertEqual(r['exit'],112)
 def test_entry_day_excluded(self):
  r=simulate_trade('2026-01-02',100,95,[110,120,130],bars([['2026-01-02',100,120,90,105],['2026-01-03',100,105,99,102]]))
  self.assertEqual(r['status'],'TIME_EXIT'); self.assertEqual(r['bars_held'],1)
 def test_entry_session_can_trigger_stop(self):
  r=simulate_trade('2026-01-01',100,95,[110,120,130],bars([['2026-01-02',100,105,94,99]]))
  self.assertEqual(r['status'],'STOP'); self.assertEqual(r['exit'],95); self.assertEqual(r['bars_held'],1)
 def test_time_exit(self):
  r=simulate_trade('2026-01-01',100,95,[110,120,130],bars([['2026-01-02',100,105,99,104],['2026-01-03',104,105,99,104]]),max_bars=2)
  self.assertEqual(r['status'],'TIME_EXIT'); self.assertEqual(r['exit'],104); self.assertEqual(r['bars_held'],2)
 def test_empty_summary(self): self.assertEqual(summarize_backtest([])['trades'],0)
if __name__=='__main__': unittest.main()
