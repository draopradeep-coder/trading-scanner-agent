"""Append-only paper signal snapshot journal (local storage)."""
import json, os, hashlib
from datetime import datetime, date
JOURNAL_FILE = "paper_signal_journal.json"
def load_journal(path=JOURNAL_FILE):
    try:
        with open(path,"r",encoding="utf-8") as f: data=json.load(f)
        return data if isinstance(data,list) else []
    except (FileNotFoundError,ValueError,TypeError): return []
def record_signal(signal,path=JOURNAL_FILE):
    item=dict(signal)
    recorded=datetime.now().isoformat(timespec="seconds")
    item.setdefault("recorded_at",recorded)
    item.setdefault("signal_date",recorded[:10])
    # Stable identity for same symbol/setup/price on same local day: prevents duplicate clicks/reruns.
    fields=["symbol","exchange","price","entry","stop_loss","target1","score","signal_date"]
    key=hashlib.sha256(json.dumps({k:item.get(k) for k in fields},sort_keys=True,default=str).encode()).hexdigest()
    item["record_id"]=key
    entries=load_journal(path)
    if any(x.get("record_id")==key for x in entries): return False,entries
    entries.append(item); tmp=path+".tmp"
    with open(tmp,"w",encoding="utf-8") as f: json.dump(entries,f,ensure_ascii=False,indent=2,default=str)
    os.replace(tmp,path); return True,entries
