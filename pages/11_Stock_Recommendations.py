import streamlit as st
from ui_theme import apply_theme
import pandas as pd
from trade_plan_helpers import load_trade_plan_candidates
from scanner_engine import refresh_remote_progress_cache
from trade_management import update_trade_status
from trade_monitor_store import load_saved_trades, save_trade_rows
st.set_page_config(page_title="TraderPrp | Stock Recommendations",page_icon="🎯",layout="wide")

apply_theme()
st.title("🎯 Stock Recommendations")
st.caption("Ranked technical watchlist from successfully analysed stocks · NSE/BSE cash equities")

if st.button("↻ Refresh latest official scan", type="primary"):
    refresh_remote_progress_cache()

progress,df,error=load_trade_plan_candidates(200,40)
if error:
    st.warning(error)
    st.stop()
records=progress.get("records",{})
analyzed=sum(x.get("status")=="analyzed" for x in records.values())
failed=sum(x.get("status")=="failed" for x in records.values())
exchange_count=int(df["exchange"].nunique()) if "exchange" in df.columns else 0
m1,m2,m3,m4=st.columns(4)
m1.metric("Stocks analysed",f"{analyzed:,}")
m2.metric("Scan failures",f"{failed:,}")
m3.metric("Qualified setups",f"{len(df):,}")
m4.metric("Exchanges covered",f"{exchange_count}/2")
st.caption(f"Latest checkpoint · {progress.get('updated','unknown')} · NSE + BSE cash equities")
st.warning("Research shortlist only. Verify current price, liquidity and market conditions. This page uses the saved daily scan; it is not a live quote feed.")
with st.expander("Scoring"):st.markdown("Trend, SMA alignment, 20-session breakout, volume and RSI checklist; scores are not profit probabilities.")
with st.sidebar:
 min_score=st.slider("Minimum score",40,100,40,5);exchanges=st.multiselect("Exchange",sorted(df.exchange.unique()),default=sorted(df.exchange.unique()));tiers=st.multiselect("Tier",["A+","A","B","C"],default=["A+","A","B","C"]);breakout=st.checkbox("Breakout only");uptrend=st.checkbox("Trend aligned only");max_rsi=st.slider("Max RSI",40,100,85)
view=df[(df.score>=min_score)&df.exchange.isin(exchanges)&df.tier.isin(tiers)&(df.rsi14.isna()|(df.rsi14<=max_rsi))].copy()
if breakout:view=view[view.breakout20==True]
if uptrend:view=view[view.trend_up==True]
if view.empty:st.info("No matches; adjust filters.");st.stop()
view=view.sort_values(["research_score","score","volume_ratio"],ascending=False)
cols=["company_name","symbol","exchange","stars","tier","score","research_stars","research_score","market_regime","relative_strength","price","entry","stop_loss","target1","target2","target3","rr_t1","rr_t2","rr_t3","rsi14","volume_ratio","breakout20","trend_up","quality_warnings"]
st.dataframe(view[[c for c in cols if c in view.columns]],use_container_width=True,hide_index=True)
pick=st.selectbox("Detailed analysis",view.symbol.astype(str).tolist(),format_func=lambda code: str(view.loc[view.symbol.astype(str)==code, "company_name"].iloc[0])+" ("+code+")");row=view[view.symbol.astype(str)==pick].iloc[0]
st.subheader(str(row.get("company_name", pick))+" ("+pick+") · "+str(row.exchange)+" · "+str(row.stars))
st.metric("Research quality", f"{int(row.get('research_score', 0))}/100", f"{int(row.get('research_stars', 1))} research stars")
st.caption(f"Market regime: {row.get('market_regime', 'Unclassified')} · Relative strength vs scanned universe: {row.get('relative_strength', 0):+.2f}%")
st.info(f"Entry research: {row.get('entry_research', 'Not available')}")
if row.get("research_flags") and row.get("research_flags") != "No major EOD research flags": st.warning(f"Research cautions: {row.get('research_flags')}")
a,b,c,d=st.columns(4);a.metric("Close",f"₹{row.price:.2f}");b.metric("Entry",f"₹{row.entry:.2f}");c.metric("SL",f"₹{row.stop_loss:.2f}");d.metric("T1",f"₹{row.target1:.2f}")
a,b,c=st.columns(3);a.metric("T1 R",f"{row.rr_t1:.2f}");b.metric("T2 R",f"{row.rr_t2:.2f}");c.metric("T3 R",f"{row.rr_t3:.2f}")
tech=[("RSI",row.rsi14),("ATR",row.atr14),("Volume ratio",row.volume_ratio),("SMA20",row.sma20),("SMA50",row.sma50),("Breakout",row.breakout20),("Trend",row.trend_up)]
st.dataframe(pd.DataFrame(tech,columns=["Indicator","Value"]),hide_index=True)
warn=row.get("quality_warnings",[])
if isinstance(warn,list) and warn:st.warning("Cautions: "+" · ".join(warn))
risk=st.number_input("Max loss ₹",min_value=1.0,value=1000.0,step=100.0);capital=st.number_input("Capital ₹",min_value=1.0,value=25000.0,step=1000.0);rps=float(row.entry-row.stop_loss);qty=max(0,min(int(risk//rps) if rps>0 else 0,int(capital//row.entry) if row.entry>0 else 0))
a,b,c=st.columns(3);a.metric("Quantity",qty);b.metric("Capital approx",f"₹{qty*row.entry:,.2f}");c.metric("SL risk",f"₹{qty*rps:,.2f}")
if st.button("Add to Trade Monitor (paper)",type="primary"):
 trades=load_saved_trades()
 if not any(t.get("symbol")==pick and t.get("entry")==float(row.entry) for t in trades):
  snap=update_trade_status(float(row.entry),float(row.stop_loss),[float(row.target1),float(row.target2),float(row.target3)],float(row.entry),remaining_qty=qty or 1)
  trades.insert(0,{"symbol":pick,"exchange":row.exchange,"entry":float(row.entry),"stop_loss":float(row.stop_loss),"target1":float(row.target1),"target2":float(row.target2),"target3":float(row.target3),"ltp":float(row.entry),"quantity":qty or 1,"source":"Stock Recommendations",**snap});save_trade_rows(trades);st.success("Added for paper monitoring and saved.")
 else:st.info("This candidate is already saved in the shared Trade Monitor.")
st.download_button("Download recommendations CSV",view.to_csv(index=False).encode("utf-8"),"TraderPrp_Recommendations.csv")
