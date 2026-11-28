import unittest
import pandas as pd
from monitoring_engine import monitor_trade
class MonitorEntrySession(unittest.TestCase):
 def test_entry_session_stop_is_seen(self):
  bars=pd.DataFrame([['2026-01-02',100,104,94,99]],columns=['Date','Open','High','Low','Close'])
  r=monitor_trade('2026-01-02',100,95,[110,120,130],bars,quantities=[3,3,4])
  self.assertEqual(r['status'],'STOP'); self.assertEqual(r['remaining_quantity'],0)
 def test_entry_session_target_is_seen(self):
  bars=pd.DataFrame([['2026-01-02',100,111,99,110]],columns=['Date','Open','High','Low','Close'])
  r=monitor_trade('2026-01-02',100,95,[110,120,130],bars,quantities=[3,3,4])
  self.assertTrue(r['targets_hit'][0]); self.assertEqual(r['events'][0]['event'],'TP1')

    def test_zero_quantity_target_tranche_not_logged(self):
        bars=pd.DataFrame([['2026-01-02',100,111,99,110]],columns=['Date','Open','High','Low','Close'])
        r=monitor_trade('2026-01-02',100,95,[110,120,130],bars,quantities=[1,0,0])
        self.assertEqual([e['event'] for e in r['events']],['TP1'])
        self.assertEqual(r['events'][0]['quantity'],1)

    def test_zero_share_tranche_not_hit(self):
        bars=pd.DataFrame([['2026-01-02',100,121,99,120]],columns=['Date','Open','High','Low','Close'])
        r=monitor_trade('2026-01-02',100,95,[110,120,130],bars,quantities=[1,0,0])
        self.assertFalse(r['targets_hit'][1])

if __name__=='__main__': unittest.main()
