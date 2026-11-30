import streamlit as st
from trade_plan_helpers import load_trade_plan_candidates

st.set_page_config(page_title="TraderPrp | Intraday Trade Plan", page_icon="⚡", layout="wide")
st.title("⚡ Intraday Trade Plan")
st.caption("Indian NSE/BSE cash equities · Pre-market watchlist only")

progress, df, error = load_trade_plan_candidates(limit=30)
if error:
    st.error(error)
    st.stop()

records = progress.get("records", {})
analyzed = sum(x.get("status") == "analyzed" for x in records.values())
failed = sum(x.get("status") == "failed" for x in records.values())
st.info(f"Snapshot time: {progress.get('updated', 'unknown')} · {analyzed:,} analyzed · {failed:,} failed")
st.error("This is NOT a live intraday signal list. It is a daily-data shortlist only. Live VWAP, opening range, intraday volume and live confirmation are not connected; do not use as intraday entry recommendations.")
watch = df.head(15).copy()
watch["Intraday trigger"] = "Wait for live VWAP + opening-range breakout + volume confirmation"
watch["Invalidation"] = "No confirmation, weak volume, price below VWAP, or market deterioration"
cols = ["symbol","exchange","tier","score","price","entry","stop_loss","target1","target2","target3","Intraday trigger","Invalidation"]
st.dataframe(watch[[c for c in cols if c in watch.columns]], use_container_width=True, hide_index=True)
st.download_button("Download daily shortlist CSV", watch.to_csv(index=False).encode("utf-8"), "TraderPrp_Daily_Shortlist.csv", "text/csv")
st.caption("Daily data does not validate an intraday setup. Use Intraday Analyzer with intraday OHLCV data for further analysis.")
