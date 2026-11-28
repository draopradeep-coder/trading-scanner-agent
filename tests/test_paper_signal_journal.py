import tempfile,os,unittest
from paper_signal_journal import record_signal,load_journal
class JournalTests(unittest.TestCase):
 def test_append_and_load(self):
  with tempfile.TemporaryDirectory() as d:
   p=os.path.join(d,'j.json'); ok,e=record_signal({'symbol':'ABC','entry':10},p); self.assertTrue(ok); self.assertEqual(len(load_journal(p)),1)
 def test_duplicate_same_day_suppressed(self):
  with tempfile.TemporaryDirectory() as d:
   p=os.path.join(d,'j.json'); sig={'symbol':'ABC','entry':10,'signal_date':'2026-11-29'}; self.assertTrue(record_signal(sig,p)[0]); ok,e=record_signal(sig,p); self.assertFalse(ok); self.assertEqual(len(e),1)
 def test_different_signal_dates_append(self):
  with tempfile.TemporaryDirectory() as d:
   p=os.path.join(d,'j.json'); record_signal({'symbol':'ABC','signal_date':'2026-11-28'},p); ok,e=record_signal({'symbol':'ABC','signal_date':'2026-11-29'},p); self.assertTrue(ok); self.assertEqual(len(e),2)
 def test_missing_journal(self):
  with tempfile.TemporaryDirectory() as d: self.assertEqual(load_journal(os.path.join(d,'none')),[])
if __name__=='__main__': unittest.main()
