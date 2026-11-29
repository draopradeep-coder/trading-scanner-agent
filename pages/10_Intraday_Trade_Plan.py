import streamlit as st
from trade_plan_helpers import load_trade_plan_candidates

st.set_page_config(page_title="TraderPrp | Intraday Trade Plan", page_icon="⚡", layout="wide")
st.title("⚡ Intraday Trade Plan")
st.caption("Indian NSE/BSE cash equities · Intraday watchlist · Monday open confirmation required")

progress, df, error = load_trade_plan_candidates(limit=30)
if error:
    st.warning(error)
    st.stop()

records = progress.get("records", {})
analyzed = sum(x.get("status") == "analyzed" for x in records.values())
failed = sum(x.get("status") == "failed" for x in records.values())
st.info(f"Daily scan snapshot: {progress.get('updated', 'unknown')} · {analyzed:,} analyzed · {failed:,} failed")
st.warning("IMPORTANT: The current scanner snapshot uses daily candles and this app has no live intraday feed. This page is a pre-market watchlist only—not a validated intraday signal. On the trading day, wait for the first 15–30 minutes and confirm price above VWAP, opening-range breakout, volume and market direction. Do not use daily entry/targets as automatic intraday orders.")

watch = df.head(15).copy()
watch["Intraday trigger"] = "Only after opening-range high + VWAP confirmation with strong volume"
watch["Invalidation"] = "Weak volume, failed breakout, price below VWAP, or gap below reference stop"
cols = ["symbol", "exchange", "tier", "score", "price", "entry", "stop_loss", "target1", "target2", "target3", "Intraday trigger", "Invalidation"]
st.dataframe(watch[[c for c in cols if c in watch.columns]], use_container_width=True, hide_index=True)
pick = st.selectbox("Select a stock for intraday observation", watch["symbol"].astype(str).tolist())
row = watch[watch["symbol"].astype(str) == pick].iloc[0]
st.subheader(f"{pick} · {row['exchange']}")
a,b,c = st.columns(3)
a.metric("Daily close reference", f"₹{row['price']:.2f}")
b.metric("Daily scanner entry", f"₹{row['entry']:.2f}")
c.metric("Reference stop", f"₹{row['stop_loss']:.2f}")
st.markdown("**Before considering a paper entry**")
st.markdown("- Check live price and avoid chasing a large opening gap.\n- Confirm price is above VWAP and opening-range high.\n- Require supportive volume and a favourable market/breadth backdrop.\n- Define the actual intraday stop and quantity before recording a paper trade.")
st.download_button("Download intraday watchlist CSV", watch.to_csv(index=False).encode("utf-8"), "TraderPrp_Intraday_Watchlist.csv", "text/csv")
st.caption("This page does not provide live quotes, VWAP, opening-range calculations or order placement. Use Intraday Analyzer with an intraday OHLCV CSV for indicator analysis.")
