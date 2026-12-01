import json
import os
import streamlit as st
import pandas as pd
from trade_management import update_trade_status

st.set_page_config(page_title="TraderPrp | Trade Monitor", page_icon="📈", layout="wide")
st.title("📈 Trade Monitor")
st.caption("Manual LTP-based monitor for Indian cash-equity trades. No orders are placed and no live feed is implied.")

STORE_FILE = "trade_monitor_records.json"

def load_saved():
    try:
        with open(STORE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except Exception:
        return []

def save_rows(rows):
    tmp = STORE_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=2)
    os.replace(tmp, STORE_FILE)

if "monitor_trades" not in st.session_state:
    st.session_state["monitor_trades"] = load_saved()

with st.expander("Backup / restore trade snapshots", expanded=False):
    rows_now = st.session_state["monitor_trades"]
    st.download_button("Download monitor JSON backup", json.dumps(rows_now,ensure_ascii=False,indent=2).encode("utf-8"), "TraderPrp_Trade_Monitor_Backup.json", "application/json", disabled=not rows_now)
    uploaded = st.file_uploader("Restore monitor backup JSON", type=["json"], key="monitor_restore")
    if uploaded is not None and st.button("Validate and restore backup", key="monitor_restore_button"):
        try:
            restored = json.load(uploaded)
            if not isinstance(restored, list) or any(not isinstance(x,dict) for x in restored):
                raise ValueError("Backup must be a list of trade-record objects.")
            required = {"symbol","entry","stop_loss","target1","target2","target3","ltp","quantity"}
            if any(not required.issubset(x.keys()) for x in restored):
                raise ValueError("One or more records are missing required trade fields.")
            st.session_state["monitor_trades"] = restored
            save_rows(restored)
            st.success(f"Restored {len(restored)} snapshots.")
            st.rerun()
        except Exception as exc:
            st.error(f"Restore failed: {exc}")

with st.form("monitor_trade_form"):
    st.subheader("Add / update a trade snapshot")
    c1,c2,c3 = st.columns(3)
    symbol = c1.text_input("Symbol", placeholder="e.g. RELIANCE").strip().upper()
    entry = c2.number_input("Entry price ₹", min_value=0.01, value=100.0, step=0.05)
    stop = c3.number_input("Stop loss ₹", min_value=0.01, value=95.0, step=0.05)
    c4,c5,c6,c7 = st.columns(4)
    t1 = c4.number_input("Target 1 ₹", min_value=0.01, value=105.0, step=0.05)
    t2 = c5.number_input("Target 2 ₹", min_value=0.01, value=110.0, step=0.05)
    t3 = c6.number_input("Target 3 ₹", min_value=0.01, value=115.0, step=0.05)
    ltp = c7.number_input("Current LTP ₹", min_value=0.01, value=100.0, step=0.05)
    qty = st.number_input("Quantity", min_value=1, value=1, step=1)
    submitted = st.form_submit_button("Evaluate trade")
if submitted:
    if not symbol:
        st.error("Enter a symbol.")
    elif not (entry > stop and t1 > entry and t2 >= t1 and t3 >= t2):
        st.error("Check price levels: stop must be below entry and targets must be ascending above entry.")
    else:
        result = update_trade_status(entry, stop, [t1,t2,t3], ltp, remaining_qty=qty)
        if result.get("status", "").startswith("Invalid"):
            st.error(result["status"])
        else:
            item = {"symbol":symbol,"entry":entry,"stop_loss":stop,"target1":t1,"target2":t2,"target3":t3,"ltp":ltp,"quantity":qty,**result}
            st.session_state["monitor_trades"].insert(0,item)
            save_rows(st.session_state["monitor_trades"])
            st.success(f"{symbol} snapshot evaluated and saved on this app instance: {result['status']}")

rows = st.session_state["monitor_trades"]
if rows:
    st.subheader("Latest trade snapshots")
    df=pd.DataFrame(rows)
    show=["symbol","entry","stop_loss","ltp","target1","target2","target3","quantity","status","targets_reached","breakeven_stop_suggestion","atr_like_1R_trailing_reference","action_guidance"]
    st.dataframe(df[[c for c in show if c in df.columns]],use_container_width=True,hide_index=True)
    st.download_button("Download snapshots CSV",df.to_csv(index=False).encode("utf-8"),"TraderPrp_Trade_Monitor.csv","text/csv")
    if st.button("Clear monitor snapshots"):
        st.session_state["monitor_trades"]=[]
        save_rows([])
        st.rerun()
else:
    st.info("No trade snapshots yet. Add a trade above to evaluate its current level status.")

st.warning("Local JSON storage may survive ordinary reruns on the same cloud instance, but Streamlit Cloud restarts/redeployments can erase it. Download a backup for durable storage. This tool is manual-price based and not connected to a live quote feed, broker, or order system.")
