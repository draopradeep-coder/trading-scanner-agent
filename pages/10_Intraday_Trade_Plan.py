import streamlit as st
import pandas as pd
from trade_plan_helpers import load_trade_plan_candidates
from trade_management import update_trade_status
from trade_monitor_store import load_saved_trades, save_trade_rows

st.set_page_config(page_title="TraderPrp | Intraday Trade Plan", page_icon="⚡", layout="wide")
st.title("⚡ Intraday Trade Plan")
st.caption("Automatically ranked NSE cash-equity candidates from the latest completed official exchange scan, prepared for the next trading session. Daily-bar references are not live intraday triggers.")

progress, df, error = load_trade_plan_candidates(500, 40, min_rr=0.0, max_rsi=100)
if error:
    st.error(error)
    st.info("No stale recommendations are shown. Refresh the Automatic Scanner after today's official NSE/BSE data is available.")
    st.stop()

records = progress.get("records", {})
analyzed = sum(x.get("status") == "analyzed" for x in records.values())
failed = sum(x.get("status") == "failed" for x in records.values())
st.success(f"Fresh scan · {progress.get('scan_date', 'unknown')} · {analyzed:,} analyzed · {failed:,} failed · Source: {progress.get('data_source', 'unverified')}")
st.caption(f"Checkpoint updated: {progress.get('updated', 'unknown')}")

# Intraday shortlist: NSE cash stocks only. Avoid BSE scrip-code-only rows,
# extended/overbought setups, and names with explicit scanner quality warnings.
nse = df[df["exchange"].astype(str).str.upper().eq("NSE")].copy()
nse["quality_warnings"] = nse.get("quality_warnings", pd.Series([[] for _ in range(len(nse))], index=nse.index))
nse["volume_ratio"] = pd.to_numeric(nse.get("volume_ratio"), errors="coerce")
nse["rsi14"] = pd.to_numeric(nse.get("rsi14"), errors="coerce")
nse["score"] = pd.to_numeric(nse.get("score"), errors="coerce")
nse["price"] = pd.to_numeric(nse.get("price"), errors="coerce")
nse["risk_pct"] = pd.to_numeric(nse.get("risk_pct"), errors="coerce")
nse["intraday_priority"] = (
    nse["score"].fillna(0)
    + nse["volume_ratio"].clip(0, 5).fillna(0) * 3
    + nse["breakout20"].astype(bool) * 5
    + nse["trend_up"].astype(bool) * 3
)
nse["Quality"] = nse.apply(
    lambda r: "Preferred" if r["score"] >= 70 and r["volume_ratio"] >= 1.5
    and r["breakout20"] and r["trend_up"]
    and (pd.isna(r["rsi14"]) or 50 <= r["rsi14"] <= 70)
    and (not isinstance(r["quality_warnings"], list) or len(r["quality_warnings"]) == 0)
    and (pd.isna(r["risk_pct"]) or r["risk_pct"] <= 8)
    else "Caution / confirmation needed", axis=1
)
nse = nse[nse["price"] > 0].sort_values(
    ["intraday_priority", "score", "volume_ratio"], ascending=False
).head(30).copy()

st.subheader("🏆 Next-session automatically ranked intraday candidates")
st.caption("Ranked dynamically from the latest completed exchange scan; not a fixed/manual watchlist. Prefer 'Preferred' rows, then confirm live VWAP, opening-range breakout, volume and liquidity on the next trading session.")
if nse.empty:
    st.warning("Today's scan has no NSE candidates for the intraday shortlist.")
    st.stop()

display_cols = ["symbol", "stars", "tier", "score", "price", "volume_ratio", "rsi14", "entry", "stop_loss", "target1", "target2", "target3", "risk_pct", "Quality"]
st.dataframe(nse[[c for c in display_cols if c in nse.columns]], width="stretch", hide_index=True)

st.subheader("Inspect a candidate")
pick = st.selectbox("NSE stock", nse.symbol.astype(str).tolist())
row = nse[nse.symbol.astype(str) == pick].iloc[0]
a, b, c, d, e = st.columns(5)
a.metric("Last daily close", f"₹{row.price:,.2f}")
b.metric("Reference stop", f"₹{row.stop_loss:,.2f}")
c.metric("Target 1", f"₹{row.target1:,.2f}")
d.metric("Target 2", f"₹{row.target2:,.2f}")
e.metric("Target 3", f"₹{row.target3:,.2f}")
warnings = row.get("quality_warnings", [])
if isinstance(warnings, list) and warnings:
    st.warning(" · ".join(warnings))
st.caption("Scanner entry/SL/targets are daily-bar reference levels, not intraday order levels. On the next market session, only consider a trade after live price holds VWAP, breaks the opening range with volume, and has acceptable liquidity. No live intraday feed is connected.")

if st.button("Add to shared Trade Monitor (paper only)", type="primary"):
    trades = load_saved_trades()
    if any(t.get("symbol") == pick and t.get("exchange") == "NSE" and float(t.get("entry", 0)) == float(row.entry) for t in trades):
        st.info("This exact candidate is already in the shared Trade Monitor.")
    else:
        snap = update_trade_status(float(row.entry), float(row.stop_loss), [float(row.target1), float(row.target2), float(row.target3)], float(row.entry), remaining_qty=1)
        trades.insert(0, {"symbol": pick, "exchange": "NSE", "entry": float(row.entry), "stop_loss": float(row.stop_loss), "target1": float(row.target1), "target2": float(row.target2), "target3": float(row.target3), "ltp": float(row.entry), "quantity": 1, "source": "Intraday Trade Plan", **snap})
        save_trade_rows(trades)
        st.success("Added to the shared paper-trade book. Open Trade Monitor to update observed LTP.")

st.download_button("Download intraday watchlist CSV", nse.to_csv(index=False).encode("utf-8"), "TraderPrp_Intraday_Watchlist.csv", "text/csv")
