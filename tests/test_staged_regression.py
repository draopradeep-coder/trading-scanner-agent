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
