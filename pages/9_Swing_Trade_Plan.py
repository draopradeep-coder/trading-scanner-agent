import streamlit as st
from ui_theme import apply_theme
from trade_plan_helpers import load_trade_plan_candidates
from scanner_engine import refresh_remote_progress_cache
from latest_scan_request import request_latest_scan
from trade_management import update_trade_status
from trade_monitor_store import load_saved_trades, save_trade_rows

st.set_page_config(page_title="TraderPrp | Swing Trade Plan", page_icon="📈", layout="wide")
apply_theme()
st.title("📈 Swing Trade Plan")
st.caption("Top 10 swing setups from the latest verified NSE/BSE official daily scan.")

action_col, reload_col = st.columns(2)
if action_col.button("⚡ Get Latest Suggestions", type="primary", width="stretch"):
    ok, message = request_latest_scan()
    if ok:
        st.session_state["latest_scan_request_time"] = __import__("datetime").datetime.now().strftime("%d %b %Y, %H:%M:%S")
        st.success(message)
    else:
        st.error(message)
if reload_col.button("↻ Reload Published Suggestions", width="stretch"):
    refresh_remote_progress_cache()
    st.rerun()

progress, df, error = load_trade_plan_candidates(10, 40)
if error:
    st.warning(error)
    st.stop()

records = progress.get("records", {})
analyzed = sum(x.get("status") == "analyzed" for x in records.values())
failed = sum(x.get("status") == "failed" for x in records.values())
st.info(
    f"Latest exchange session: {progress.get('scan_date', 'unknown')} · "
    f"Checkpoint updated: {progress.get('updated', 'unknown')} · "
    f"{analyzed:,} analysed · {failed:,} failed · Top {len(df)} plans"
)
st.warning("Daily-bar research plans. Confirm live price, liquidity, market context and stop before entry.")

if df.empty:
    st.info("No qualifying swing setups in the latest scan.")
    st.stop()

cols = ["company_name", "symbol", "exchange", "stars", "tier", "score", "research_stars", "research_score", "market_regime", "relative_strength", "price", "entry",
        "stop_loss", "target1", "target2", "target3", "rr_t1", "rr_t2", "rr_t3",
        "volume_ratio", "rsi14", "breakout20", "trend_up"]
st.dataframe(df[[c for c in cols if c in df.columns]], use_container_width=True, hide_index=True)

pick = st.selectbox("Choose swing candidate", df.symbol.astype(str).tolist())
row = df[df.symbol.astype(str) == pick].iloc[0]
st.subheader(f"{row.get('company_name', pick)} ({pick}) · {row.exchange} · {row.stars}")
st.metric("Research quality", f"{int(row.get('research_score', 0))}/100", f"{int(row.get('research_stars', 1))} research stars")
st.caption(f"Market regime: {row.get('market_regime', 'Unclassified')} · Relative strength vs scanned universe: {row.get('relative_strength', 0):+.2f}%")
st.info(f"Entry research: {row.get('entry_research', 'Not available')}")
if row.get("research_flags") and row.get("research_flags") != "No major EOD research flags":
    st.warning(f"Research cautions: {row.get('research_flags')}")
a, b, c, d = st.columns(4)
a.metric("Entry", f"₹{row.entry:.2f}")
b.metric("SL", f"₹{row.stop_loss:.2f}")
c.metric("T1", f"₹{row.target1:.2f}")
d.metric("R/R", f"{row.rr_t1:.2f}R")

warn = row.get("quality_warnings", [])
if isinstance(warn, list) and warn:
    st.warning(" · ".join(warn))

if st.button("Add to Trade Monitor (paper only)", type="primary"):
    trades = load_saved_trades()
    if not any(t.get("symbol") == pick and t.get("entry") == float(row.entry) for t in trades):
        snap = update_trade_status(
            float(row.entry), float(row.stop_loss),
            [float(row.target1), float(row.target2), float(row.target3)],
            float(row.entry), remaining_qty=1
        )
        trades.insert(0, {
            "symbol": pick, "exchange": row.exchange, "entry": float(row.entry),
            "stop_loss": float(row.stop_loss), "target1": float(row.target1),
            "target2": float(row.target2), "target3": float(row.target3),
            "ltp": float(row.entry), "quantity": 1, "source": "Swing Trade Plan", **snap
        })
        save_trade_rows(trades)
        st.success("Added for paper tracking and saved.")
    else:
        st.info("Already added in this session.")

st.download_button("Download swing CSV", df.to_csv(index=False).encode("utf-8"),
                   "TraderPrp_Swing_Trade_Plans.csv")
