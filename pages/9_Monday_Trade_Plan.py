import pandas as pd
import streamlit as st
from ui_theme import apply_theme
from trade_management import update_trade_status
from trade_monitor_store import load_saved_trades, save_trade_rows
from trade_plan_helpers import load_trade_plan_candidates
from scanner_engine import refresh_remote_progress_cache
from datetime import date

st.set_page_config(page_title="TraderPrp | Next Session Plan", page_icon="🗓️", layout="wide")

apply_theme()
st.title("🗓️ Next Session Plan")
st.caption(f"{date.today().isoformat()} · Indian NSE/BSE cash equities only · Research and paper-trading workflow")

if st.button("↻ Refresh latest official scan", type="primary"):
    refresh_remote_progress_cache()


# Read the durable, verified scanner checkpoint (GitHub snapshot fallback),
# not only Streamlit's temporary per-instance file. This prevents Cloud restarts
# from incorrectly telling users to rescan when the completed scan is already saved.
progress, df, load_error = load_trade_plan_candidates(
    limit=5000, min_score=40, min_rr=0.0, max_rsi=100
)
if load_error:
    st.warning(load_error)
    st.info("Your saved scanner checkpoint is not being deleted here. Do not start a fresh scan just because this page cannot currently load it.")
    st.stop()
if df is None or df.empty:
    st.info("The saved official scanner checkpoint has no qualifying risk/reward setups.")
    st.stop()

records = progress.get("records", {})
required = ["symbol", "exchange", "price", "entry", "stop_loss", "target1", "target2", "target3", "score"]
missing = [c for c in required if c not in df.columns]
if missing:
    st.error("Saved scanner records are missing required plan fields: " + ", ".join(missing))
    st.stop()

df = df.dropna(subset=["price", "entry", "stop_loss", "target1", "target2", "target3"])
df = df[(df["entry"] > df["stop_loss"]) & (df["target1"] > df["entry"])]
df = df.sort_values(["score", "volume_ratio"], ascending=False).head(10).copy()
if df.empty:
    st.warning("No valid risk/reward plans were found in the saved scan.")
    st.stop()

updated = progress.get("updated", "unknown")
analyzed = sum(x.get("status") == "analyzed" for x in records.values())
failed = sum(x.get("status") == "failed" for x in records.values())
st.info(f"Using saved daily-bar scan snapshot: {updated} · {analyzed:,} analyzed · {failed:,} failed · {len(df)} ranked plans shown. Refresh the scanner first if you want a newer snapshot.")
st.warning("These are conditional watchlist plans, not live recommendations or market orders. Prices come from the saved daily scan. Confirm Monday's opening price, liquidity, spread and volume before any paper entry. Skip a stock if it gaps materially above the reference entry or below the stop.")

df["risk_per_share"] = df["entry"] - df["stop_loss"]
df["rr_t1"] = (df["target1"] - df["entry"]) / df["risk_per_share"]
df["rr_t2"] = (df["target2"] - df["entry"]) / df["risk_per_share"]
df["rr_t3"] = (df["target3"] - df["entry"]) / df["risk_per_share"]
df["plan_type"] = "Swing / multi-session"
df["entry_rule"] = "Reference only: wait for Monday price/volume confirmation near entry"
df["exit_rule"] = "Exit/reassess at stop; consider partial booking at T1/T2 and final review at T3"

swing, intraday = st.tabs(["Swing trade plans", "Intraday watchlist"])
with swing:
    st.subheader("Ranked swing / momentum plans")
    st.caption("Entry is the latest scanned daily close reference. Stop and targets are the scanner's ATR-based levels.")
    cols = ["company_name", "symbol", "exchange", "tier", "score", "price", "entry", "stop_loss", "target1", "target2", "target3", "rr_t1", "rr_t2", "rr_t3", "volume_ratio", "rsi14", "quality_warnings"]
    st.dataframe(df[[c for c in cols if c in df.columns]], use_container_width=True, hide_index=True)
    pick = st.selectbox("Select a stock to review / add to paper monitor", df["symbol"].astype(str).tolist())
    row = df[df["symbol"].astype(str) == pick].iloc[0]
    st.markdown(f"**{pick} ({row['exchange']})** · Score {int(row['score'])}/100 · Tier {row.get('tier', '—')}")
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Entry reference", f"₹{row['entry']:.2f}")
    m2.metric("Stop loss", f"₹{row['stop_loss']:.2f}")
    m3.metric("Target 1", f"₹{row['target1']:.2f}")
    m4.metric("Reward / risk to T1", f"{row['rr_t1']:.2f}R")
    warnings = row.get("quality_warnings", [])
    if isinstance(warnings, str) and warnings:
        st.warning(warnings)
    elif isinstance(warnings, list) and warnings:
        st.warning(" · ".join(warnings))
    else:
        st.caption("No scanner quality warning recorded; this is not a guarantee.")
    if st.button("Add this plan to Trade Monitor (paper only)", type="primary"):
        trades = load_saved_trades()
        exists = any(t.get("symbol") == pick and t.get("exchange") == row["exchange"]
                     and float(t.get("entry", 0)) == float(row["entry"]) for t in trades)
        if exists:
            st.info("This symbol and entry are already in the shared Trade Monitor.")
        else:
            snapshot = update_trade_status(float(row["entry"]), float(row["stop_loss"]),
                [float(row["target1"]), float(row["target2"]), float(row["target3"])],
                float(row["entry"]), remaining_qty=1)
            trades.insert(0, {
                "symbol": pick, "exchange": row["exchange"], "entry": float(row["entry"]),
                "stop_loss": float(row["stop_loss"]), "target1": float(row["target1"]),
                "target2": float(row["target2"]), "target3": float(row["target3"]),
                "ltp": float(row["entry"]), "quantity": 1, "source": "Next Session Plan",
                **snapshot
            })
            save_trade_rows(trades)
            st.success("Added to the shared Trade Monitor for paper tracking. No order was placed.")
    st.download_button("Download Monday trade plans CSV", df.to_csv(index=False).encode("utf-8"), "TraderPrp_Next_Session_Trade_Plan.csv", "text/csv", use_container_width=True)

with intraday:
    st.subheader("Intraday watchlist — confirmation required")
    st.warning("The current app has daily candles only and no live intraday feed. It cannot calculate a valid opening range, VWAP or live intraday entry/exit. Do not treat these levels as intraday signals.")
    intraday_df = df.head(10).copy()
    intraday_df["Monday check"] = "Observe first 15–30 min; require price above VWAP and opening-range high with supportive volume"
    intraday_df["invalid_if"] = "Gap below stop, weak volume, failed breakout, or broad-market deterioration"
    st.dataframe(intraday_df[["company_name", "symbol", "exchange", "score", "price", "entry", "stop_loss", "target1", "Monday check", "invalid_if"]], use_container_width=True, hide_index=True)

st.subheader("Paper-trading workflow")
st.markdown("1. Review the market regime and breadth.  2. Confirm the stock's Monday price action and liquidity.  3. Add only valid plans to Trade Monitor.  4. Enter the observed LTP manually and record exit/partial-booking decisions.")
st.caption("The shared paper-trade book and scan progress use app-instance storage and may reset after a Streamlit Cloud restart. Export your records. This is educational research, not financial advice.")
