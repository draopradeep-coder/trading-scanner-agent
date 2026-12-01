"""Durable best-effort JSON persistence for paper trade-monitor snapshots."""
import json, os
STORE_FILE = "trade_monitor_records.json"
def load_saved_trades():
    try:
        with open(STORE_FILE, "r", encoding="utf-8") as f:
            data=json.load(f)
        return data if isinstance(data,list) else []
    except Exception:
        return []
def save_trade_rows(rows):
    tmp=STORE_FILE+".tmp"
    with open(tmp,"w",encoding="utf-8") as f:
        json.dump(rows,f,ensure_ascii=False,indent=2)
    os.replace(tmp,STORE_FILE)
