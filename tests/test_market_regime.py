import unittest
import pandas as pd
from market_regime import historical_regime_series

class RegimeSeries(unittest.TestCase):
    def test_labels_align_and_early_unknown(self):
        idx=pd.date_range('2025-01-01',periods=70,freq='D')
        close=pd.Series(range(100,170),index=idx,dtype=float)
        result=historical_regime_series(close)
        self.assertEqual(result.index.tolist(),close.index.tolist())
        self.assertTrue((result.iloc[:54]=='UNKNOWN').all())
        self.assertIn(result.iloc[-1],['BULLISH','BEARISH','SIDEWAYS / MIXED','UNKNOWN'])
    def test_missing_values_cleaned(self):
        idx=pd.date_range('2025-01-01',periods=65,freq='D')
        close=pd.Series(range(100,165),index=idx,dtype=float); close.iloc[5]=float('nan')
        result=historical_regime_series(close)
        self.assertNotIn(idx[5],result.index)
        self.assertEqual(len(result),64)

if __name__=='__main__': unittest.main()
