import unittest
import pandas as pd
import numpy as np
from intraday_signal_engine import scan_intraday_bars
class Intraday(unittest.TestCase):
 def bars(self,n=45):
  idx=pd.date_range('2026-01-01 09:15',periods=n,freq='5min'); close=np.linspace(100,110,n); return pd.DataFrame({'Open':close-.1,'High':close+.2,'Low':close-.2,'Close':close,'Volume':np.full(n,1000)},index=idx)
 def test_uptrend_returns(self):
  r=scan_intraday_bars(self.bars()); self.assertEqual(r['status'],'analyzed'); self.assertGreaterEqual(r['score'],0); self.assertLessEqual(r['score'],100)
 def test_short_input(self): self.assertEqual(scan_intraday_bars(self.bars(12))['status'],'insufficient_data')
 def test_missing_column(self):
  d=self.bars().drop(columns=['Volume']); self.assertEqual(scan_intraday_bars(d)['status'],'invalid_data')
 def test_no_future_indicators_output_bounds(self):
  r=scan_intraday_bars(self.bars()); self.assertGreater(r['entry'],r['stop_loss']); self.assertGreater(r['target1'],r['entry'])

 def test_zero_volume_is_rejected(self):
  d=self.bars(); d['Volume']=0
  r=scan_intraday_bars(d); self.assertEqual(r['status'],'invalid_data')
 def test_inconsistent_ohlc_is_rejected(self):
  d=self.bars(); d.iloc[-1,d.columns.get_loc('High')]=d.iloc[-1]['Close']-1
  r=scan_intraday_bars(d); self.assertEqual(r['status'],'invalid_data')
 def test_vwap_uses_typical_price(self):
  d=self.bars(); d.iloc[-1,d.columns.get_loc('High')]=d.iloc[-1]['Close']+2
  r=scan_intraday_bars(d)
  expected=((d['High']+d['Low']+d['Close'])/3*d['Volume']).sum()/d['Volume'].sum()
  self.assertAlmostEqual(r['vwap'],round(expected,2),places=2)

if __name__=='__main__': unittest.main()
