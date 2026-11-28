import streamlit as st
import pandas as pd
from intraday_signal_engine import scan_intraday_bars
st.set_page_config(page_title="TraderPrp | Intraday Analyzer",page_icon="⚡",layout="wide")
st.title("⚡ Intraday OHLCV Analyzer")
st.warning("This page analyzes uploaded intraday bars only. No live broker/data-feed connection is active.")
st.caption("Upload CSV containing timestamp/date and OHLCV columns for a stock. Use completed bars only.")
file=st.file_uploader("Upload intraday OHLCV CSV",type=["csv"])
if file is not None:
 try:
  df=pd.read_csv(file)
  if "Date" in df.columns: df["Date"]=pd.to_datetime(df["Date"],errors="coerce"); df=df.set_index("Date")
  elif "Datetime" in df.columns: df["Datetime"]=pd.to_datetime(df["Datetime"],errors="coerce"); df=df.set_index("Datetime")
  elif "Timestamp" in df.columns: df["Timestamp"]=pd.to_datetime(df["Timestamp"],errors="coerce"); df=df.set_index("Timestamp")
  result=scan_intraday_bars(df)
  if result.get("status")=="analyzed":
   st.subheader(result["signal"])
   a,b,c,d=st.columns(4); a.metric("Score",result["score"]/100); b.metric("Price",f"₹{result['price']:.2f}"); c.metric("VWAP",f"₹{result['vwap']:.2f}"); d.metric("Volume ratio",result["volume_ratio"])
   st.dataframe(pd.DataFrame([result]),use_container_width=True)
   st.caption("Signal score is indicator confluence, not a win probability or recommendation. Verify bar interval, timestamps and market-session boundaries.")
  else: st.error(result.get("reason",result["status"]))
 except Exception as e: st.error(f"CSV analysis error: {e}")
else: st.info("Upload a CSV to analyze.")
