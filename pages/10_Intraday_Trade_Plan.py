import streamlit as st
import pandas as pd
from trade_plan_helpers import load_trade_plan_candidates
from trade_management import update_trade_status
from trade_monitor_store import load_saved_trades, save_trade_rows

st.set_page_config(page_title="TraderPrp | Intraday Trade Plan", page_icon="⚡", layout="wide")
st.title("⚡ Intraday Trade Plan")
st.caption("Pre-market priorities plus a broad ranked candidate pool. Lower-quality setups are shown with warnings instead of silently disappearing.")

# User-selected priorities are a watchlist, not automatic BUY calls.
PRIORITY_WATCHLIST = [
    {"symbol": "FORTIS", "exchange": "NSE", "priority": 1, "focus": "Primary watch"},
    {"symbol": "CYIENT", "exchange": "NSE", "priority": 2, "focus": "Primary watch"},
    {"symbol": "NETWEB", "exchange": "NSE", "priority": 3, "focus": "Secondary watch"},
]
st.subheader("⭐ Priority Watchlist")
st.caption("Your selected focus for this session. A stock becomes actionable only after today's scan data and live-market confirmation are available.")
progress, df, error = load_trade_plan_candidates(200, 40, min_rr=0.0, max_rsi=100)
if error:
    st.dataframe(pd.DataFrame([
        {**item, "scan status": "Awaiting today's verified scan", "trade status": "No entry until confirmed"}
        for item in PRIORITY_WATCHLIST
    ]), hide_index=True, use_container_width=True)
    st.warning(error)
    st.info("The priority names remain visible, but TraderPrp will not invent prices, entry triggers, stop-losses or targets while verified data is unavailable.")
    st.stop()

records = progress.get("records", {})
analyzed = sum(x.get("status") == "analyzed" for x in records.values())
failed = sum(x.get("status") == "failed" for x in records.values())
st.info(f"Snapshot: {progress.get('updated', 'unknown')} · {analyzed:,} analyzed · {failed:,} failed · {len(df):,} eligible setups")

# Match exchange symbols safely, tolerating common suffix formats.
symbol_key = df["symbol"].astype(str).str.upper().str.replace(r"\.(NS|BO)$", "", regex=True)
priority_rows = []
for item in PRIORITY_WATCHLIST:
    matches = df[(symbol_key == item["symbol"]) & (df["exchange"].astype(str).str.upper() == item["exchange"])]
    if matches.empty:
        priority_rows.append({**item, "scan status": "Not in eligible scan results", "trade status": "Wait — no verified setup"})
    else:
        row = matches.sort_values("score", ascending=False).iloc[0]
        priority_rows.append({
            **item,
            "scan status": "Eligible in today's scan",
            "stars": row.get("stars", ""),
            "score": row.get("score", ""),
            "last daily close": row.get("price", ""),
            "reference entry": row.get("entry", ""),
            "stop loss": row.get("stop_loss", ""),
            "target 1": row.get("target1", ""),
            "target 2": row.get("target2", ""),
            "target 3": row.get("target3", ""),
            "trade status": "Wait for live VWAP + opening-range + volume confirmation",
        })
st.dataframe(pd.DataFrame(priority_rows), hide_index=True, use_container_width=True)

# Make the key trade levels unmistakable on mobile as well as desktop.
st.subheader("Priority stock levels · daily-scan references")
def _level_text(value):
    try:
        return f"₹{float(value):,.2f}" if pd.notna(value) else "—"
    except (TypeError, ValueError):
        return "—"

for item in priority_rows:
    st.markdown(f"**{item['symbol']} · {item['focus']}**")
    if item.get("scan status") != "Eligible in today's scan":
        st.info(f"{item['symbol']}: {item['trade status']}. Entry, stop-loss and targets will appear when a valid setup is available.")
        continue
    level_cols = st.columns(6)
    level_values = [
        ("Last close", item.get("last daily close")),
        ("Entry reference", item.get("reference entry")),
        ("Stop loss", item.get("stop loss")),
        ("Target 1", item.get("target 1")),
        ("Target 2", item.get("target 2")),
        ("Target 3", item.get("target 3")),
    ]
    for col, (label, value) in zip(level_cols, level_values):
        col.metric(label, _level_text(value))

st.warning("These are watchlist candidates, not BUY orders. The shortlist deliberately shows positive-R/R candidates even when they fall below the preferred 1.5R or RSI 75 quality guide; check the quality flags and do not treat a weak setup as actionable. Daily-bar prices are reference levels only. Confirm live price, VWAP, opening-range breakout, traded volume and liquidity during market hours. No live intraday feed is connected.")
 The shortlist deliberately shows positive-R/R candidates even when they fall below the preferred 1.5R or RSI 75 quality guide; check the quality flags and do not treat a weak setup as actionable. Daily-bar prices are reference levels only. Confirm live price, VWAP, opening-range breakout, traded volume and liquidity during market hours. No live intraday feed is connected.")

if df.empty:
    st.info("No additional candidates pass the current quality filters.")
    st.stop()

watch = df.copy()
watch["intraday_priority"] = watch["score"] + watch["breakout20"].astype(int) * 5 + watch["volume_ratio"].clip(0, 3) * 3 + watch["trend_up"].astype(int) * 3
watch = watch.sort_values(["intraday_priority", "score", "volume_ratio"], ascending=False).head(30).copy()
watch["Quality flag"] = watch.apply(lambda r: "Preferred" if r["rr_t1"] >= 1.5 and (pd.isna(r["rsi14"]) or r["rsi14"] <= 75) else "Caution: below 1.5R" if r["rr_t1"] < 1.5 else "Caution: RSI above 75", axis=1)
watch["Session confirmation"] = "VWAP + opening-range breakout + volume"
watch["Invalidation"] = "Below VWAP / failed breakout / weak volume"
cols = ["symbol", "exchange", "stars", "tier", "score", "price", "entry", "stop_loss", "target1", "target2", "target3", "rsi14", "rr_t1", "volume_ratio", "breakout20", "trend_up", "Quality flag", "Session confirmation", "Invalidation"]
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
