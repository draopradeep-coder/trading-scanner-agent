import pandas as pd
from datetime import datetime, timezone
from scanner_engine import load_progress

# Prevent saved recommendations from silently being reused indefinitely.
MAX_SNAPSHOT_AGE_HOURS = 72

def load_trade_plan_candidates(limit=30):
    progress = load_progress()
    if not progress or not progress.get("records"):
        return None, None, "No saved scanner results found. Run Automatic Scanner first."
    updated = progress.get("updated")
    if not updated:
        return progress, None, "Scanner snapshot has no timestamp. Run Automatic Scanner again."
    try:
        stamp = pd.Timestamp(updated)
        if stamp.tzinfo is None:
            stamp = stamp.tz_localize("UTC")
        age_hours = (pd.Timestamp.now(tz="UTC") - stamp.tz_convert("UTC")).total_seconds() / 3600
    except Exception:
        return progress, None, "Scanner timestamp is invalid. Run Automatic Scanner again."
    if age_hours > MAX_SNAPSHOT_AGE_HOURS:
        return progress, None, f"STALE SCAN BLOCKED: snapshot is {age_hours:.1f} hours old (limit {MAX_SNAPSHOT_AGE_HOURS}). Refresh Automatic Scanner before using any plans."

    records = progress.get("records", {})
    rows = [
        rec.get("result") for rec in records.values()
        if rec.get("status") == "analyzed" and rec.get("candidate") and isinstance(rec.get("result"), dict)
    ]
    if not rows:
        return progress, None, "No qualifying candidates in the saved scan yet."
    df = pd.DataFrame(rows)
    required = ["symbol", "exchange", "price", "entry", "stop_loss", "target1", "target2", "target3", "score"]
    missing = [c for c in required if c not in df.columns]
    if missing:
        return progress, None, "Saved scanner results are missing: " + ", ".join(missing)
    df = df.dropna(subset=["price", "entry", "stop_loss", "target1", "target2", "target3"])
    df = df[(df["entry"] > df["stop_loss"]) & (df["target1"] > df["entry"])]
    sort_cols = [c for c in ["score", "volume_ratio"] if c in df.columns]
    if sort_cols:
        df = df.sort_values(sort_cols, ascending=False)
    df = df.head(limit).copy()
    if df.empty:
        return progress, None, "No valid long-side risk/reward plans found."
    risk = df["entry"] - df["stop_loss"]
    df["rr_t1"] = (df["target1"] - df["entry"]) / risk
    df["rr_t2"] = (df["target2"] - df["entry"]) / risk
    df["rr_t3"] = (df["target3"] - df["entry"]) / risk
    return progress, df, None
