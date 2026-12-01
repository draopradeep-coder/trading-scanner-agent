"""Shared, freshness-checked daily scanner candidate loader."""
from datetime import datetime
from zoneinfo import ZoneInfo
import pandas as pd
from scanner_engine import load_progress

def load_trade_plan_candidates(limit=200, min_score=40):
    progress=load_progress()
    if not progress or not progress.get("records"):
        return None, None, "No saved scanner results found. Run Automatic Scanner first."
    today=datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat()
    scan_date=progress.get("scan_date")
    if scan_date != today:
        return progress, None, f"Scanner snapshot is dated {scan_date or 'unknown'}, not today ({today}). Run today's scan to avoid stale plans."
    rows=[rec.get("result") for rec in progress["records"].values() if rec.get("status")=="analyzed" and isinstance(rec.get("result"),dict)]
    if not rows:
        return progress, None, "No successful analysis records are available yet."
    df=pd.DataFrame(rows)
    required=["symbol","exchange","price","entry","stop_loss","target1","target2","target3","score"]
    missing=[c for c in required if c not in df.columns]
    if missing:return progress,None,"Missing saved fields: "+", ".join(missing)
    df=df.dropna(subset=["price","entry","stop_loss","target1","target2","target3","score"])
    df=df[(df.entry>df.stop_loss)&(df.target1>df.entry)&(df.score>=min_score)].copy()
    if df.empty:return progress,None,f"No valid setups with score >= {min_score}."
    df["stars"]=df.score.apply(lambda s:"★★★★★" if s>=85 else "★★★★☆" if s>=70 else "★★★☆☆" if s>=55 else "★★☆☆☆")
    sort_cols=[c for c in ["score","breakout20","volume_ratio","trend_up"] if c in df.columns]
    if sort_cols:df=df.sort_values(sort_cols,ascending=[False]*len(sort_cols))
    risk=df.entry-df.stop_loss
    for n in (1,2,3):df[f"rr_t{n}"]=(df[f"target{n}"]-df.entry)/risk
    return progress,df.head(max(1,int(limit))).copy(),None
