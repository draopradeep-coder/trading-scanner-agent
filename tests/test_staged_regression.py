import unittest
from staged_portfolio_engine import simulate_staged_portfolio
from sector_exposure import portfolio_sector_exposure
def trade(symbol,date,bars): return {'symbol':symbol,'entry_date':date,'entry':100,'stop':95,'target1':110,'target2':120,'target3':130,'staged_bar_path':bars}
def path(bars): return [{'Date':d,'Open':o,'High':h,'Low':l,'Close':c} for d,o,h,l,c in bars]
class Regression(unittest.TestCase):
 def test_gap_stop(self):
  r=simulate_staged_portfolio([trade('G','2026-01-01',path([('2026-01-02',90,92,89,90)]))]); self.assertEqual(r['trades'][0]['net_pnl'],-1000)
 def test_same_symbol_overlap(self):
  bars=path([('2026-01-02',100,105,99,104),('2026-01-03',104,105,99,104)])
  r=simulate_staged_portfolio([trade('A','2026-01-01',bars),trade('A','2026-01-02',bars)]); self.assertTrue(any('Already holding' in x['reason'] for x in r['skipped_trades']))
 def test_sector_exposure(self):
  r=portfolio_sector_exposure([{'symbol':'A','quantity':10,'entry':100,'stop':95,'sector':'Bank'},{'symbol':'B','quantity':5,'entry':200,'stop':190,'sector':'Bank'}],10000); self.assertEqual(float(r.iloc[0].position_value),2000)
 def test_empty_sector(self): self.assertTrue(portfolio_sector_exposure([],10000).empty)
 def test_tp1_breakeven_stop(self):
  bars=path([('2026-01-02',100,111,99,110),('2026-01-03',110,112,99,100)]); r=simulate_staged_portfolio([trade('T','2026-01-01',bars)]); self.assertEqual(r['trades'][0]['status'],'STOP'); self.assertAlmostEqual(r['trades'][0]['net_pnl'],330)
 def test_samebar_stop_priority(self):
  bars=path([('2026-01-02',100,111,94,100)]); r=simulate_staged_portfolio([trade('A','2026-01-01',bars)]); self.assertEqual(r['trades'][0]['status'],'STOP')
 def test_open_at_end(self):
  bars=path([('2026-01-02',100,105,99,104)]); r=simulate_staged_portfolio([trade('O','2026-01-01',bars)]); self.assertEqual(r['trades'][0]['status'],'OPEN')
 def test_limits_skip(self):
  bars=path([('2026-01-02',100,105,99,104),('2026-01-03',104,105,99,104)]); r=simulate_staged_portfolio([trade('A','2026-01-01',bars),trade('B','2026-01-01',bars)],starting_capital=1000,max_allocation_pct=.1,max_positions=1); self.assertTrue(r['skipped_trades'])
 def test_reconciliation(self):
  bars=path([('2026-01-02',100,111,99,110),('2026-01-03',110,131,109,130)]); s=simulate_staged_portfolio([trade('A','2026-01-01',bars)])['summary']; self.assertAlmostEqual(s['starting_capital']+s['net_pnl'],s['ending_capital'])

 def test_invalid_capital(self):
  with self.assertRaises(ValueError): simulate_staged_portfolio([],starting_capital=0)
 def test_chronological_order(self):
  b=path([("2026-01-02",100,105,99,104),("2026-01-03",104,105,99,104)])
  r=simulate_staged_portfolio([trade("Z","2026-01-03",b),trade("A","2026-01-01",b)])
  self.assertEqual(r["trades"][0]["symbol"],"A")
 def test_allocation_ceiling(self):
  b=path([("2026-01-02",100,105,99,104),("2026-01-03",104,105,99,104)])
  r=simulate_staged_portfolio([trade("A","2026-01-01",b)],starting_capital=100000,max_allocation_pct=.1)
  self.assertLessEqual(r["trades"][0]["capital"],10000)

if __name__=='__main__': unittest.main()


 def test_active_profit_included_in_sizing_equity(self):
  b1=path([('2026-01-02',100,111,99,110),('2026-01-03',110,111,109,110),('2026-01-04',110,111,109,110)])
  b2=path([('2026-01-03',100,105,99,104),('2026-01-04',104,105,99,104)])
  r=simulate_staged_portfolio([trade('A','2026-01-01',b1),trade('B','2026-01-02',b2)],starting_capital=100000,risk_pct=.01)
  self.assertEqual(len(r['trades']),2)
  self.assertGreater(r['trades'][1]['quantity'],r['trades'][0]['quantity'])
