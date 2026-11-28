"""Intraday cash-equity signal engine. Accepts OHLCV bars supplied by caller; no live feed assumptions."""
import numpy as np
import pandas as pd
def scan_intraday_bars(bars, min_bars=30):
    """Return a diagnostic signal from chronological intraday OHLCV bars.
    Requires columns Open High Low Close Volume and DatetimeIndex or Date.
    Uses previous completed bars and last bar only; caller must supply completed bars.
    """
    if bars is None or len(bars)<min_bars: return {"status":"insufficient_data","reason":f"Need at least {min_bars} bars"}
    df=bars.copy()
    if isinstance(df.columns,pd.MultiIndex): df.columns=df.columns.get_level_values(0)
    if "Date" in df.columns: df=df.set_index("Date")
    df=df.sort_index()
    for c in ["Open","High","Low","Close","Volume"]:
        if c not in df.columns: return {"status":"invalid_data","reason":f"Missing {c}"}
        df[c]=pd.to_numeric(df[c],errors="coerce")
    df=df.dropna(subset=["Open","High","Low","Close","Volume"])
    if len(df)<min_bars or (df["Close"]<=0).any() or (df["Volume"]<0).any(): return {"status":"invalid_data","reason":"Invalid or insufficient OHLCV bars"}
    close=df.Close; high=df.High; low=df.Low; volume=df.Volume
    vwap=(df.Close*df.Volume).cumsum()/df.Volume.cumsum().replace(0,np.nan)
    ema9=close.ewm(span=9,adjust=False).mean(); ema20=close.ewm(span=20,adjust=False).mean()
    tr=pd.concat([high-low,(high-close.shift()).abs(),(low-close.shift()).abs()],axis=1).max(axis=1)
    atr=tr.rolling(14).mean()
    avgvol=volume.iloc[-21:-1].mean() if len(df)>21 else volume.iloc[:-1].mean()
    volratio=float(volume.iloc[-1]/avgvol) if avgvol and np.isfinite(avgvol) else 0.0
    px=float(close.iloc[-1]); vv=float(vwap.iloc[-1]); e9=float(ema9.iloc[-1]); e20=float(ema20.iloc[-1]); av=float(atr.iloc[-1]) if np.isfinite(atr.iloc[-1]) else float(tr.mean())
    score=(25 if px>vv else 0)+(25 if e9>e20 else 0)+(20 if px>float(high.iloc[-2]) else 0)+(15 if volratio>=1.5 else 0)+(15 if px>float(df.Open.iloc[-1]) else 0)
    side="LONG" if score>=60 and px>vv and e9>e20 else "WATCH"
    stop=px-1.2*av if av>0 else None; risk=px-stop if stop is not None else None
    return {"status":"analyzed","signal":side,"score":int(score),"price":round(px,2),"vwap":round(vv,2),"ema9":round(e9,2),"ema20":round(e20,2),"atr14":round(av,2),"volume_ratio":round(volratio,2),"entry":round(px,2),"stop_loss":round(stop,2) if stop is not None else None,"target1":round(px+risk,2) if risk else None,"target2":round(px+2*risk,2) if risk else None,"target3":round(px+3*risk,2) if risk else None,"warnings":["Uses supplied bars only; no broker/live feed is connected","Signals are indicative and require paper validation"]}
