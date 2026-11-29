import streamlit as st
from trade_plan_helpers import load_trade_plan_candidates
from trade_management import update_trade_status

st.set_page_config(page_title="TraderPrp | Swing Trade Plan", page_icon="📈", layout="wide")
st.title("📈 Swing Trade Plan")
st.caption("Indian NSE/BSE cash equities · Multi-session setups · Generated from the saved daily scanner snapshot")

progress, df, error = load_trade_plan_candidates()
if error:
    st.warning(error)
    st.stop()

records = progress.get("records", {})
analyzed = sum(x.get("status") == "analyzed" for x in records.values())
failed = sum(x.get("status") == "failed" for x in records.values())
st.info(f"Snapshot: {progress.get('updated', 'unknown')} · {analyzed:,} analyzed · {failed:,} failed · {len(df)} ranked plans")
st.warning("These are conditional research plans, not live recommendations. Confirm current price, liquidity and market conditions before a paper entry. Skip if price gaps materially above entry or below stop.")

cols = ["symbol", "exchange", "tier", "score", "price", "entry", "stop_loss", "target1", "target2", "target3", "rr_t1", "rr_t2", "rr_t3", "volume_ratio", "rsi14"]
st.dataframe(df[[c for c in cols if c in df.columns]], use_container_width=True, hide_index=True)
pick = st.selectbox("Choose a swing candidate", df["symbol"].astype(str).tolist())
row = df[df["symbol"].astype(str) == pick].iloc[0]
st.subheader(f"{pick} · {row['exchange']}")
a,b,c,d = st.columns(4)
a.metric("Entry reference", f"₹{row['entry']:.2f}")
b.metric("Stop loss", f"₹{row['stop_loss']:.2f}")
c.metric("Target 1", f"₹{row['target1']:.2f}")
d.metric("Reward / risk", f"{row['rr_t1']:.2f}R")
warnings = row.get("quality_warnings", [])
if isinstance(warnings, str) and warnings:
    st.warning(warnings)
elif isinstance(warnings, list) and warnings:
    st.warning(" · ".join(warnings))
if st.button("Add swing plan to Trade Monitor (paper only)", type="primary"):
    trades = st.session_state.setdefault("monitor_trades", [])
    if any(t.get("symbol") == pick and t.get("entry") == float(row["entry"]) for t in trades):
        st.info("This plan is already in the current session's Trade Monitor.")
    else:
        snapshot = update_trade_status(float(row["entry"]), float(row["stop_loss"]), [float(row["target1"]), float(row["target2"]), float(row["target3"])], float(row["entry"]), remaining_qty=1)
        trades.insert(0, {"symbol":pick,"entry":float(row["entry"]),"stop_loss":float(row["stop_loss"]),"target1":float(row["target1"]),"target2":float(row["target2"]),"target3":float(row["target3"]),"ltp":float(row["entry"]),"quantity":1,"source":"Swing Trade Plan",**snapshot})
        st.success("Added for paper monitoring. Update the manual LTP in Trade Monitor; no order was placed.")
st.download_button("Download swing plans CSV", df.to_csv(index=False).encode("utf-8"), "TraderPrp_Swing_Trade_Plans.csv", "text/csv")
st.caption("Daily-bar ATR levels are references, not guaranteed execution prices. Trade monitor and scan state may reset after an app restart.")
