import streamlit as st
from trade_plan_helpers import load_trade_plan_candidates
st.set_page_config(page_title="TraderPrp | Intraday Trade Plan",page_icon="⚡",layout="wide")
st.title("⚡ Intraday Trade Plan")
st.caption("Provisional shortlist using all successfully analysed stocks · NSE/BSE cash equities")
progress,df,error=load_trade_plan_candidates(200,40)
if error:st.warning(error);st.stop()
records=progress.get("records",{}); analyzed=sum(x.get("status")=="analyzed" for x in records.values()); failed=sum(x.get("status")=="failed" for x in records.values())
st.info(f"Snapshot {progress.get('updated','unknown')} · {analyzed} analyzed · {failed} failed")
st.warning("Daily data only—not a live intraday signal. Confirm VWAP, opening-range breakout, volume, liquidity and market direction after open.")
df["intraday_priority"]=df.score+df.breakout20.astype(int)*5+df.volume_ratio.clip(0,3)*3+df.trend_up.astype(int)*3
watch=df.sort_values(["intraday_priority","score","volume_ratio"],ascending=False).head(30).copy()
watch["Trigger"]="Confirm VWAP + opening-range breakout + volume"
watch["Invalidation"]="Below VWAP / failed breakout / weak volume"
cols=["symbol","exchange","stars","tier","score","price","entry","stop_loss","target1","target2","target3","rsi14","volume_ratio","breakout20","trend_up","Trigger","Invalidation"]
st.subheader("Top provisional intraday watchlist")
st.dataframe(watch[[c for c in cols if c in watch.columns]],use_container_width=True,hide_index=True)
pick=st.selectbox("Inspect stock",watch.symbol.astype(str).tolist()); row=watch[watch.symbol.astype(str)==pick].iloc[0]
st.subheader(f"{pick} · {row.exchange}")
a,b,c=st.columns(3);a.metric("Scanned close",f"₹{row.price:.2f}");b.metric("Entry ref",f"₹{row.entry:.2f}");c.metric("Stop",f"₹{row.stop_loss:.2f}")
st.caption("Avoid gap chasing. Define actual intraday stop and quantity.")
st.download_button("Download intraday CSV",watch.to_csv(index=False).encode("utf-8"),"TraderPrp_Intraday_Watchlist.csv")
