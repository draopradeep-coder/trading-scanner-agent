import unittest
from portfolio_engine import simulate_portfolio

def trade(sym,entrydate,exitdate,entry,stop,exit,price_path=None):
 return {'symbol':sym,'signal_date':entrydate,'entry_date':entrydate,'exit_date':exitdate,'entry':entry,'stop':stop,'exit':exit,'status':'TEST','price_path':price_path or []}
class Portfolio(unittest.TestCase):
 def test_reconciliation_and_integer_quantity(self):
  t=trade('A','2026-01-01','2026-01-03',100,95,110,[{'date':'2026-01-02','close':105}])
  r=simulate_portfolio([t],starting_capital=100000,risk_pct=.01,max_allocation_pct=.2)
  self.assertTrue(r['summary']['equity_curve_reconciles']); self.assertEqual(r['summary']['ending_capital'],r['summary']['starting_capital']+r['summary']['net_pnl']); self.assertGreater(r['trades'][0]['quantity'],0)
 def test_same_symbol_overlap_skipped(self):
  a=trade('A','2026-01-01','2026-01-05',100,95,110); b=trade('A','2026-01-02','2026-01-06',100,95,110)
  r=simulate_portfolio([a,b]); self.assertTrue(any(x['reason']=='same_symbol_position_active' for x in r['skipped_trades']))
 def test_max_positions_limit(self):
  a=trade('A','2026-01-01','2026-01-05',100,95,110); b=trade('B','2026-01-02','2026-01-06',100,95,110)
  r=simulate_portfolio([a,b],max_positions=1); self.assertTrue(any(x['reason']=='max_positions_reached' for x in r['skipped_trades']))
 def test_allocation_cap(self):
  a=trade('A','2026-01-01','2026-01-05',100,95,110)
  r=simulate_portfolio([a],max_allocation_pct=.1); self.assertLessEqual(r['trades'][0]['capital_used'],10000)
 def test_empty_input(self): self.assertEqual(simulate_portfolio([],starting_capital=100000)['summary']['trade_count'],0)
if __name__=='__main__': unittest.main()
