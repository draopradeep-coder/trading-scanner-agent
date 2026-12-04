"""Shared daily scanner candidate loader with conservative quality filters."""
from datetime import datetime
from zoneinfo import ZoneInfo
import pandas as pd
from scanner_engine import load_progress
import json
import requests

REMOTE_STATE_URL = "https://raw.githubusercontent.com/draopradeep-coder/trading-scanner-agent/scanner-state/scanner_progress.json"
OFFICIAL_SOURCE = "NSE+BSE official UDiFF bhavcopy"


def _load_verified_checkpoint():
    """Load compact durable NSE snapshot before falling back to the full checkpoint."""
    progress = load_progress()
    if progress and isinstance(progress.get("records"), dict) and progress.get("data_source") == OFFICIAL_SOURCE:
        return progress
    try:
        compact_url = REMOTE_STATE_URL.replace("scanner_progress.json", "scanner_snapshot.json")
        response = requests.get(compact_url, timeout=(5, 30))
        response.raise_for_status()
        remote = response.json()
        rows = remote.get("records") if isinstance(remote, dict) else None
        if isinstance(remote, dict) and remote.get("data_source") == OFFICIAL_SOURCE and isinstance(rows, list) and remote.get("scan_date"):
            remote["records"] = {f"{item.get('exchange', '')}:{item.get('symbol', '')}": item for item in rows if isinstance(item, dict)}
            remote["snapshot_only"] = True
            return remote
    except (requests.RequestException, ValueError, TypeError):
        pass
    try:
        response = requests.get(REMOTE_STATE_URL, timeout=(10, 60))
        response.raise_for_status()
        remote = response.json()
        if isinstance(remote, dict) and isinstance(remote.get("records"), dict) and remote.get("data_source") == OFFICIAL_SOURCE:
            return remote
    except (requests.RequestException, ValueError, TypeError):
        pass
    return progress

def load_trade_plan_candidates(limit=200, min_score=40, min_rr=1.5, max_rsi=75):
    progress = _load_verified_checkpoint()
    if not progress or not progress.get("records"):
        return None, None, "No saved scanner results found. Run Automatic Scanner first."
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat()
    scan_date = progress.get("scan_date")
    if scan_date != today:
        return progress, None, f"Scanner snapshot is dated {scan_date or 'unknown'}, not today ({today}). Run today's scan to avoid stale plans."
    rows = [rec.get("result") for rec in progress["records"].values() if rec.get("status") == "analyzed" and isinstance(rec.get("result"), dict)]
    if not rows:
        return progress, None, "No successful analysis records are available yet."
    df = pd.DataFrame(rows)
    required = ["symbol", "exchange", "price", "entry", "stop_loss", "target1", "target2", "target3", "score"]
    missing = [c for c in required if c not in df.columns]
    if missing:
        return progress, None, "Missing saved fields: " + ", ".join(missing)
    df = df.dropna(subset=["price", "entry", "stop_loss", "target1", "target2", "target3", "score"]).copy()
    df = df[(df.entry > df.stop_loss) & (df.target1 > df.entry) & (df.score >= min_score)].copy()
    if df.empty:
        return progress, None, f"No valid setups with score >= {min_score}."
    risk = df.entry - df.stop_loss
    for n in (1, 2, 3):
        df[f"rr_t{n}"] = (df[f"target{n}"] - df.entry) / risk
    df["rsi14"] = pd.to_numeric(df.get("rsi14", pd.Series(index=df.index, dtype=float)), errors="coerce")
    df = df[df.rr_t1 >= min_rr].copy()
    if "rsi14" in df.columns:
        df = df[df.rsi14.isna() | (df.rsi14 <= max_rsi)].copy()
    if df.empty:
        return progress, None, f"No setups pass minimum {min_rr:.1f}R target-1 and RSI <= {max_rsi} (missing RSI retained)."
    df["stars"] = df.score.apply(lambda s: "★★★★★" if s >= 85 else "★★★★☆" if s >= 70 else "★★★☆☆" if s >= 55 else "★★☆☆☆")
    sort_cols = [c for c in ["score", "breakout20", "volume_ratio", "trend_up"] if c in df.columns]
    if sort_cols:
        df = df.sort_values(sort_cols, ascending=[False] * len(sort_cols))
    return progress, df.head(max(1, int(limit))).copy(), None
