import streamlit as st
import pandas as pd
from trade_plan_helpers import load_trade_plan_candidates
from trade_management import update_trade_status

st.set_page_config(page_title="TraderPrp | Stock Recommendations", page_icon="🎯", layout="wide")
st.title("🎯 Stock Recommendations")
st.caption("Ranked NSE/BSE cash-equity candidates · Daily technical scan · Research and paper-planning only")

progress, df, error = load_trade_plan_candidates(limit=200)
if error:
    st.warning(error)
    st.stop()

records = progress.get("records", {})
analyzed = sum(x.get("status") == "analyzed" for x in records.values())
failed = sum(x.get("status") == "failed" for x in records.values())
updated = progress.get("updated", "unknown")

st.info(f"Scanner snapshot: {updated}  |  {analyzed:,} analyzed  |  {failed:,} failed  |  {len(df):,} valid candidates")
st.warning("These are algorithmically ranked watchlist candidates, not guaranteed or personalized buy calls. Data is from the saved daily scan and may be stale. Verify current NSE/BSE price, corporate actions, liquidity, market conditions and live chart before acting. No live feed or orders are connected.")

with st.expander("How the recommendation score works", expanded=False):
    st.markdown("- 25 points: price above SMA20.\n- 25 points: SMA20 above SMA50.\n- 20 points: close above prior 20-session high.\n- 15 points: volume at least 1.5× its 20-session average.\n- 15 points: RSI between 50 and 70.\n- Tiers: A+ ≥85, A ≥70, B ≥55, C below 55. The score is a technical checklist score—not probability of profit.")

top = df.copy()
top["display"] = top["symbol"].astype(str) + " (" + top["exchange"].astype(str) + ")"
with st.sidebar:
    st.subheader("Recommendation filters")
    min_score = st.slider("Minimum score", 0, 100, 40, 5)
    exchange_filter = st.multiselect("Exchange", sorted(top["exchange"].dropna().unique().tolist()), default=sorted(top["exchange"].dropna().unique().tolist()))
    tier_filter = st.multiselect("Quality tier", ["A+", "A", "B", "C"], default=["A+", "A", "B", "C"])
    breakout_only = st.checkbox("Breakout candidates only", value=False)
    trend_only = st.checkbox("Uptrend only", value=False)
    max_rsi = st.slider("Maximum RSI", 40, 100, 80, 1)

filtered = top[
    (top["score"] >= min_score)
    & top["exchange"].isin(exchange_filter)
    & top["tier"].isin(tier_filter)
    & (top["rsi14"] <= max_rsi)
].copy()
if breakout_only and "breakout20" in filtered:
    filtered = filtered[filtered["breakout20"] == True]
if trend_only and "trend_up" in filtered:
    filtered = filtered[filtered["trend_up"] == True]

if filtered.empty:
    st.warning("No candidates match the selected filters. Widen the filters or refresh the scanner.")
    st.stop()

filtered["risk_per_share"] = filtered["entry"] - filtered["stop_loss"]
filtered["risk_pct"] = filtered["risk_per_share"] / filtered["entry"] * 100
filtered["rr_t1"] = (filtered["target1"] - filtered["entry"]) / filtered["risk_per_share"]
filtered["rr_t2"] = (filtered["target2"] - filtered["entry"]) / filtered["risk_per_share"]
filtered["rr_t3"] = (filtered["target3"] - filtered["entry"]) / filtered["risk_per_share"]

m1,m2,m3,m4 = st.columns(4)
m1.metric("Candidates shown", f"{len(filtered):,}")
m2.metric("A / A+ setups", int(filtered["tier"].isin(["A+", "A"]).sum()))
m3.metric("20-day breakouts", int(filtered.get("breakout20", pd.Series(False, index=filtered.index)).fillna(False).sum()))
m4.metric("Uptrend candidates", int(filtered.get("trend_up", pd.Series(False, index=filtered.index)).fillna(False).sum()))

st.subheader("Ranked recommendation shortlist")
table_cols = ["symbol","exchange","tier","score","price","entry","stop_loss","target1","target2","target3","risk_pct","rr_t1","rr_t2","rr_t3","rsi14","volume_ratio","breakout20","trend_up"]
st.dataframe(filtered[[c for c in table_cols if c in filtered.columns]], use_container_width=True, hide_index=True)

filtered["display"] = filtered["symbol"].astype(str) + " (" + filtered["exchange"].astype(str) + ")"
pick = st.selectbox("Open full stock analysis", filtered["display"].tolist())
row = filtered[filtered["display"] == pick].iloc[0]

st.divider()
st.header(f"{row['symbol']} · {row['exchange']}")
st.caption(f"Technical tier {row['tier']} · Score {int(row['score'])}/100 · {row.get('setup','Daily technical setup')}")
a,b,c,d,e = st.columns(5)
a.metric("Last scanned close", f"₹{row['price']:.2f}")
b.metric("Entry reference", f"₹{row['entry']:.2f}")
c.metric("Stop loss", f"₹{row['stop_loss']:.2f}")
d.metric("Target 1", f"₹{row['target1']:.2f}")
e.metric("Risk / share", f"₹{row['risk_per_share']:.2f}")

st.markdown("**Targets and reward-to-risk**")
x,y,z = st.columns(3)
x.metric("Target 1", f"₹{row['target1']:.2f}", f"{row['rr_t1']:.2f}R")
y.metric("Target 2", f"₹{row['target2']:.2f}", f"{row['rr_t2']:.2f}R")
z.metric("Target 3", f"₹{row['target3']:.2f}", f"{row['rr_t3']:.2f}R")

st.markdown("**Technical indicators**")
tech = [
    ("RSI (14)", f"{row['rsi14']:.1f}"),
    ("ATR (14)", f"₹{row['atr14']:.2f}"),
    ("Volume vs 20-day avg", f"{row['volume_ratio']:.2f}×"),
    ("SMA 20", f"₹{row['sma20']:.2f}"),
    ("SMA 50", f"₹{row['sma50']:.2f}"),
    ("Distance above SMA20", f"{row.get('extension_pct', 0):.2f}%"),
    ("Stop distance", f"{row.get('risk_pct', 0):.2f}%"),
    ("20-day breakout", "Yes" if row.get("breakout20") else "No"),
    ("Trend: price > SMA20 > SMA50", "Yes" if row.get("trend_up") else "No"),
]
st.dataframe(pd.DataFrame(tech, columns=["Metric","Value"]), use_container_width=True, hide_index=True)

warnings = row.get("quality_warnings", [])
if isinstance(warnings, str) and warnings:
    st.warning(warnings)
elif isinstance(warnings, list) and warnings:
    if warnings:
        st.warning("Quality / caution flags: " + " · ".join(warnings))
    else:
        st.success("No scanner quality flags were recorded. This does not remove market risk.")
else:
    st.caption("No quality-warning field available in this scan record.")

st.subheader("Position sizing calculator")
st.caption("Illustrative cash-equity quantity based on the selected entry and stop. Adjust for slippage, charges and your own risk limits.")
risk_budget = st.number_input("Maximum planned loss for this trade (₹)", min_value=1.0, value=1000.0, step=100.0)
capital_budget = st.number_input("Maximum capital allocation (₹)", min_value=1.0, value=25000.0, step=1000.0)
risk_qty = int(risk_budget // row["risk_per_share"]) if row["risk_per_share"] > 0 else 0
capital_qty = int(capital_budget // row["entry"]) if row["entry"] > 0 else 0
qty = max(0, min(risk_qty, capital_qty))
q1,q2,q3 = st.columns(3)
q1.metric("Suggested max quantity", f"{qty:,}")
q2.metric("Approx. capital", f"₹{qty * row['entry']:,.2f}")
q3.metric("Planned loss at SL", f"₹{qty * row['risk_per_share']:,.2f}")

if st.button("Add selected stock to Trade Monitor (paper only)", type="primary"):
    trades = st.session_state.setdefault("monitor_trades", [])
    symbol = str(row["symbol"])
    entry = float(row["entry"])
    if any(t.get("symbol") == symbol and t.get("entry") == entry for t in trades):
        st.info("This stock and entry reference are already in the current session's Trade Monitor.")
    else:
        snapshot = update_trade_status(entry, float(row["stop_loss"]), [float(row["target1"]), float(row["target2"]), float(row["target3"])], entry, remaining_qty=qty or 1)
        trades.insert(0, {"symbol":symbol,"exchange":row["exchange"],"entry":entry,"stop_loss":float(row["stop_loss"]),"target1":float(row["target1"]),"target2":float(row["target2"]),"target3":float(row["target3"]),"ltp":entry,"quantity":qty or 1,"source":"Stock Recommendations",**snapshot})
        st.success("Added to Trade Monitor for paper tracking. No order was placed.")

st.download_button("Download filtered recommendations CSV", filtered.drop(columns=["display"], errors="ignore").to_csv(index=False).encode("utf-8"), "TraderPrp_Stock_Recommendations.csv", "text/csv", use_container_width=True)
st.caption("Methodology: daily OHLCV technical scan using trend, breakout, volume and RSI. ATR-based stop and targets are planning references only. This does not include fundamentals, news catalysts, circuit limits, live intraday confirmation or broker execution.")
