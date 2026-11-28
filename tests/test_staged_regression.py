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
  r=portfolio_sector_exposure([{'symbol':'A','quantity':10,'entry':100,'stop':95,'sector':'Bank'},{'symbol':'B','quantity':5,'entry':200,'stop':190,'sector':'Bank'},{'symbol':'C','quantity':4,'entry':100,'stop':90,'sector':'Unknown'}],10000)
  bank=r[r.sector=='Bank'].iloc[0]; self.assertEqual(bank.position_value,2000); self.assertEqual(bank.initial_risk,100)
 def test_empty_sector(self): self.assertTrue(portfolio_sector_exposure([],10000).empty)
if __name__=='__main__': unittest.main()

 def test_tp1_then_breakeven_stop(self):
  bars=path([('2026-01-02',100,111,99,110),('2026-01-03',110,112,99,100)])
  r=simulate_staged_portfolio([trade('T','2026-01-01',bars)])
  self.assertEqual(r['trades'][0]['status'],'STOP')
  self.assertAlmostEqual(r['trades'][0]['net_pnl'],330,places=2)
 def test_same_bar_stop_and_target_stop_first(self):
  bars=path([('2026-01-02',100,111,94,100)])
  r=simulate_staged_portfolio([trade('A','2026-01-01',bars)])
  self.assertEqual(r['trades'][0]['status'],'STOP')
 def test_open_at_data_end(self):
  bars=path([('2026-01-02',100,105,99,104)])
  r=simulate_staged_portfolio([trade('O','2026-01-01',bars)])
  self.assertEqual(r['trades'][0]['status'],'OPEN')
 def test_capital_and_position_limit_skip(self):
  bars=path([('2026-01-02',100,105,99,104),('2026-01-03',104,105,99,104)])
  r=simulate_staged_portfolio([trade('A','2026-01-01',bars),trade('B','2026-01-01',bars)],starting_capital=1000,max_allocation_pct=.1,max_positions=1)
  self.assertGreaterEqual(len(r['skipped_trades']),1)
 def test_pnl_equity_reconciliation(self):
  bars=path([('2026-01-02',100,111,99,110),('2026-01-03',110,131,109,130)])
  r=simulate_staged_portfolio([trade('A','2026-01-01',bars)])
  s=r['summary']; self.assertAlmostEqual(s['starting_capital']+s['net_pnl'],s['ending_capital'],places=2)

 def test_tp1_then_breakeven_stop(self):
  bars=path([('2026-01-02',100,111,99,110),('2026-01-03',110,112,99,100)])
  r=simulate_staged_portfolio([trade('T','2026-01-01',bars)])
  self.assertEqual(r['trades'][0]['status'],'STOP')
  self.assertAlmostEqual(r['trades'][0]['net_pnl'],330,places=2)
 def test_same_bar_stop_and_target_stop_first(self):
  bars=path([('2026-01-02',100,111,94,100)])
  r=simulate_staged_portfolio([trade('A','2026-01-01',bars)])
  self.assertEqual(r['trades'][0]['status'],'STOP')
 def test_open_at_data_end(self):
  bars=path([('2026-01-02',100,105,99,104)])
  r=simulate_staged_portfolio([trade('O','2026-01-01',bars)])
  self.assertEqual(r['trades'][0]['status'],'OPEN')
 def test_capital_and_position_limit_skip(self):
  bars=path([('2026-01-02',100,105,99,104),('2026-01-03',104,105,99,104)])
  r=simulate_staged_portfolio([trade('A','2026-01-01',bars),trade('B','2026-01-01',bars)],starting_capital=1000,max_allocation_pct=.1,max_positions=1)
  self.assertGreaterEqual(len(r['skipped_trades']),1)
 def test_pnl_equity_reconciliation(self):
  bars=path([('2026-01-02',100,111,99,110),('2026-01-03',110,131,109,130)])
  r=simulate_staged_portfolio([trade('A','2026-01-01',bars)])
  s=r['summary']; self.assertAlmostEqual(s['starting_capital']+s['net_pnl'],s['ending_capital'],places=2)

if __name__ == '__main__': unittest.main()
