import streamlit as st
import pandas as pd
from trade_plan_helpers import load_trade_plan_candidates
from trade_management import update_trade_status
from trade_monitor_store import load_saved_trades, save_trade_rows

st.set_page_config(page_title="TraderPrp | Intraday Trade Plan", page_icon="⚡", layout="wide")
st.title("⚡ Intraday Trade Plan")
st.caption("Prior-session daily-bar candidates to prepare an intraday watchlist. This is not a live intraday signal or an opening recommendation.")
progress, df, error = load_trade_plan_candidates(200, 40)
if error:
    st.warning(error)
    st.info("This page becomes available after today's official NSE/BSE scan has saved successful analysis records.")
    st.stop()

records = progress.get("records", {})
analyzed = sum(x.get("status") == "analyzed" for x in records.values())
failed = sum(x.get("status") == "failed" for x in records.values())
st.info(f"Snapshot: {progress.get('updated', 'unknown')} · {analyzed:,} analyzed · {failed:,} failed · {len(df):,} eligible setups")
st.warning("Use this only to prepare a watchlist. On the session, confirm live price, VWAP, opening-range breakout, traded volume and liquidity. Do not chase a gap-up. No live feed is connected.")

if df.empty:
    st.info("No candidates pass the current quality filters.")
    st.stop()

watch = df.copy()
watch["intraday_priority"] = watch["score"] + watch["breakout20"].astype(int) * 5 + watch["volume_ratio"].clip(0, 3) * 3 + watch["trend_up"].astype(int) * 3
watch = watch.sort_values(["intraday_priority", "score", "volume_ratio"], ascending=False).head(30).copy()
watch["Session confirmation"] = "VWAP + opening-range breakout + volume"
watch["Invalidation"] = "Below VWAP / failed breakout / weak volume"
cols = ["symbol", "exchange", "stars", "tier", "score", "price", "entry", "stop_loss", "target1", "target2", "target3", "rsi14", "volume_ratio", "breakout20", "trend_up", "Session confirmation", "Invalidation"]
st.subheader("Top provisional intraday watchlist")
st.dataframe(watch[[c for c in cols if c in watch.columns]], use_container_width=True, hide_index=True)

pick = st.selectbox("Inspect candidate", watch.symbol.astype(str).tolist())
row = watch[watch.symbol.astype(str) == pick].iloc[0]
st.subheader(f"{pick} · {row.exchange} · {row.stars}")
a, b, c, d = st.columns(4)
a.metric("Last daily close", f"₹{row.price:.2f}")
b.metric("Reference entry", f"₹{row.entry:.2f}")
c.metric("Reference stop", f"₹{row.stop_loss:.2f}")
d.metric("Target 1", f"₹{row.target1:.2f}")
warnings = row.get("quality_warnings", [])
if isinstance(warnings, list) and warnings:
    st.warning(" · ".join(warnings))
st.caption("The reference entry is the last daily close, not an executable intraday trigger. Recalculate risk using the actual entry if a setup confirms.")

if st.button("Add to shared Trade Monitor (paper only)", type="primary"):
    trades = load_saved_trades()
    if any(t.get("symbol") == pick and t.get("exchange") == row.exchange and float(t.get("entry", 0)) == float(row.entry) for t in trades):
        st.info("This exact candidate is already in the shared Trade Monitor.")
    else:
        snap = update_trade_status(float(row.entry), float(row.stop_loss), [float(row.target1), float(row.target2), float(row.target3)], float(row.entry), remaining_qty=1)
        trades.insert(0, {"symbol": pick, "exchange": row.exchange, "entry": float(row.entry), "stop_loss": float(row.stop_loss), "target1": float(row.target1), "target2": float(row.target2), "target3": float(row.target3), "ltp": float(row.entry), "quantity": 1, "source": "Intraday Trade Plan", **snap})
        save_trade_rows(trades)
        st.success("Added to the shared paper-trade book. Open Trade Monitor to update observed LTP.")

st.download_button("Download intraday watchlist CSV", watch.to_csv(index=False).encode("utf-8"), "TraderPrp_Intraday_Watchlist.csv", "text/csv")
