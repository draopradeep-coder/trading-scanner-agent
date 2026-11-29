import streamlit as st
import pandas as pd
from trade_management import update_trade_status

st.set_page_config(page_title="TraderPrp | Trade Monitor", page_icon="📈", layout="wide")
st.title("📈 Trade Monitor")
st.caption("Manual LTP-based monitor for Indian cash-equity trades. No orders are placed and no live feed is implied.")

if "monitor_trades" not in st.session_state:
    st.session_state["monitor_trades"] = []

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
    else:
        result = update_trade_status(entry, stop, [t1,t2,t3], ltp, remaining_qty=qty)
        if result.get("status", "").startswith("Invalid"):
            st.error(result["status"])
        else:
            item = {"symbol":symbol,"entry":entry,"stop_loss":stop,"target1":t1,"target2":t2,"target3":t3,"ltp":ltp,"quantity":qty,**result}
            st.session_state["monitor_trades"].insert(0,item)
            st.success(f"{symbol} snapshot evaluated: {result['status']}")

rows = st.session_state["monitor_trades"]
if rows:
    st.subheader("Latest trade snapshots")
    df=pd.DataFrame(rows)
    show=["symbol","entry","stop_loss","ltp","target1","target2","target3","quantity","status","targets_reached","breakeven_stop_suggestion","atr_like_1R_trailing_reference","action_guidance"]
    st.dataframe(df[[c for c in show if c in df.columns]],use_container_width=True,hide_index=True)
    st.download_button("Download snapshots CSV",df.to_csv(index=False).encode("utf-8"),"TraderPrp_Trade_Monitor.csv","text/csv")
    if st.button("Clear monitor snapshots"):
        st.session_state["monitor_trades"]=[]
        st.rerun()
else:
    st.info("No trade snapshots yet. Add a trade above to evaluate its current level status.")

st.warning("This tool evaluates the price you enter manually. It is not connected to a live quote feed, broker, or order system. A daily candle cannot reliably establish the intraday order in which targets and stops were hit.")
