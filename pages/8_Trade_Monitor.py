import json
import streamlit as st
from ui_theme import apply_theme
import pandas as pd
from trade_management import update_trade_status
from trade_monitor_store import load_saved_trades, save_trade_rows
from trade_plan_helpers import _attach_company_names

st.set_page_config(page_title="TraderPrp | Trade Monitor", page_icon="📋", layout="wide")

apply_theme()
st.title("📋 Trade Monitor")
st.caption("One shared paper-trade book for Stock Recommendations and both trade-plan pages. Prices are entered manually; no live quote feed, broker connection or orders.")

trades = load_saved_trades()

with st.expander("Backup / restore", expanded=False):
    st.download_button("Download JSON backup", json.dumps(trades, ensure_ascii=False, indent=2).encode("utf-8"), "TraderPrp_Trade_Monitor_Backup.json", "application/json", disabled=not trades)
    uploaded = st.file_uploader("Restore a previous JSON backup", type=["json"], key="monitor_restore")
    if uploaded is not None and st.button("Validate and restore", key="monitor_restore_button"):
        try:
            restored = json.load(uploaded)
            required = {"symbol", "entry", "stop_loss", "target1", "target2", "target3", "ltp", "quantity"}
            if not isinstance(restored, list) or any(not isinstance(x, dict) or not required.issubset(x) for x in restored):
                raise ValueError("Backup must be a list of trade records with all required price and quantity fields.")
            for item in restored:
                if not (float(item["entry"]) > float(item["stop_loss"]) and float(item["target1"]) > float(item["entry"]) and float(item["target2"]) >= float(item["target1"]) and float(item["target3"]) >= float(item["target2"])):
                    raise ValueError(f"Invalid price levels in {item.get('symbol', 'a trade')}.")
            save_trade_rows(restored)
            st.success(f"Restored {len(restored)} paper trades.")
            st.rerun()
        except Exception as exc:
            st.error(f"Restore failed: {exc}")

if trades:
    df = _attach_company_names(pd.DataFrame(trades))
    total = len(trades)
    active = sum(str(x.get("status", "IN TRADE")) == "IN TRADE" for x in trades)
    targets = sum("TARGET" in str(x.get("status", "")) for x in trades)
    stopped = sum("STOP LOSS" in str(x.get("status", "")) for x in trades)
    a, b, c, d = st.columns(4)
    a.metric("Saved trades", total)
    b.metric("Still in trade", active)
    c.metric("Target reached", targets)
    d.metric("Stop reached", stopped)
    st.subheader("Open / recent paper trades")
    display = ["company_name", "symbol", "exchange", "source", "entry", "ltp", "stop_loss", "target1", "target2", "target3", "quantity", "status", "targets_reached", "action_guidance"]
    st.dataframe(df[[x for x in display if x in df.columns]], use_container_width=True, hide_index=True)

    labels = [f"{i + 1}. {x.get('company_name') or x.get('symbol', 'UNKNOWN')} ({x.get('symbol', 'UNKNOWN')}) · {x.get('exchange', '')} · Entry ₹{float(x.get('entry', 0)):.2f}" for i, x in enumerate(df.to_dict("records"))]
    selected_label = st.selectbox("Select a trade to update its manually observed LTP", labels)
    idx = labels.index(selected_label)
    selected = trades[idx]
    with st.form("update_trade_ltp"):
        ltp = st.number_input("Observed LTP ₹", min_value=0.01, value=float(selected.get("ltp", selected["entry"])), step=0.05)
        submitted = st.form_submit_button("Update trade status")
    if submitted:
        result = update_trade_status(selected["entry"], selected["stop_loss"], [selected["target1"], selected["target2"], selected["target3"]], ltp, remaining_qty=selected.get("quantity"), previous_targets_reached=selected.get("targets_reached", []))
        if str(result.get("status", "")).startswith("Invalid"):
            st.error(result["status"])
        else:
            trades[idx] = {**selected, **result, "ltp": float(ltp)}
            save_trade_rows(trades)
            st.success(f"{selected['symbol']} updated: {result['status']}.")
            st.rerun()

    st.download_button("Download trades CSV", df.to_csv(index=False).encode("utf-8"), "TraderPrp_Trade_Monitor.csv", "text/csv")
    if st.button("Clear all saved paper trades", type="secondary"):
        save_trade_rows([])
        st.rerun()
else:
    st.info("No paper trades yet. Add a candidate from Stock Recommendations, Intraday Trade Plan or Swing Trade Plan.")

st.divider()
with st.expander("Add a manual paper trade"):
    with st.form("manual_trade_form"):
        c1, c2, c3 = st.columns(3)
        symbol = c1.text_input("Symbol", placeholder="RELIANCE").strip().upper()
        exchange = c2.selectbox("Exchange", ["NSE", "BSE"])
        qty = c3.number_input("Quantity", min_value=1, value=1, step=1)
        c4, c5, c6 = st.columns(3)
        entry = c4.number_input("Entry ₹", min_value=0.01, value=100.0, step=0.05)
        stop = c5.number_input("Stop loss ₹", min_value=0.01, value=95.0, step=0.05)
        ltp = c6.number_input("Observed LTP ₹", min_value=0.01, value=100.0, step=0.05)
        c7, c8, c9 = st.columns(3)
        t1 = c7.number_input("Target 1 ₹", min_value=0.01, value=105.0, step=0.05)
        t2 = c8.number_input("Target 2 ₹", min_value=0.01, value=110.0, step=0.05)
        t3 = c9.number_input("Target 3 ₹", min_value=0.01, value=115.0, step=0.05)
        add = st.form_submit_button("Save manual paper trade")
    if add:
        if not symbol or not (entry > stop and t1 > entry and t2 >= t1 and t3 >= t2):
            st.error("Enter a symbol and valid levels: stop below entry, targets ascending above entry.")
        else:
            result = update_trade_status(entry, stop, [t1, t2, t3], ltp, remaining_qty=qty)
            trades.insert(0, {"symbol": symbol, "exchange": exchange, "entry": entry, "stop_loss": stop, "target1": t1, "target2": t2, "target3": t3, "ltp": ltp, "quantity": qty, "source": "Manual", **result})
            save_trade_rows(trades)
            st.success(f"{symbol} saved to the shared paper-trade book.")
            st.rerun()

st.warning("Trade status is based only on the LTP you enter. This does not track intraday price sequencing, gaps, charges or actual fills. JSON storage is local to this app instance; download backups regularly, especially before redeployments.")
