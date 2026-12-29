import concurrent.futures
from datetime import time

import pandas as pd
import streamlit as st
from ui_theme import apply_theme

from public_intraday_feed import fetch_intraday_bars
from live_intraday_strategy import evaluate_live_setup
from trade_plan_helpers import load_trade_plan_candidates
from scanner_engine import refresh_remote_progress_cache
from latest_scan_request import request_latest_scan
from trade_management import update_trade_status
from trade_monitor_store import load_saved_trades, save_trade_rows

st.set_page_config(page_title="TraderPrp | Live Intraday Suggestions", page_icon="⚡", layout="wide")

apply_theme()
st.title("⚡ Live Intraday Strategy Suggestions")
st.caption("NSE cash equities · 1-minute candles · VWAP + 15-minute opening range breakout + EMA trend + volume confirmation")

IST = "Asia/Kolkata"
MAX_LIVE_AGE_MINUTES = 5
MAX_SYMBOLS = 10


@st.cache_data(ttl=45, show_spinner=False)
def cached_intraday(symbol):
    return fetch_intraday_bars(symbol, "NSE")



@st.fragment(run_every="60s")
def render_live_suggestions():
    action_col, reload_col = st.columns(2)
    if action_col.button("⚡ Get Latest Suggestions", type="primary", width="stretch"):
        ok, message = request_latest_scan()
        if ok:
            st.session_state["latest_scan_request_time"] = pd.Timestamp.now(tz=IST).strftime("%d %b %Y, %H:%M:%S IST")
            st.success(message)
        else:
            st.error(message)
    if reload_col.button("↻ Reload Published Suggestions", width="stretch"):
        refresh_remote_progress_cache()
        cached_intraday.clear()
        st.rerun()

    # Reload the daily shortlist inside the fragment. The fragment reruns every
    # minute, so a newly published official scan is reflected without a full-page
    # browser reload.
    progress, daily, error = load_trade_plan_candidates(5000, 55, min_rr=1.5, max_rsi=75)
    if error:
        st.error(error)
        st.info("The live intraday shortlist uses the latest valid exchange scan. No stale daily recommendations are shown.")
        st.stop()

    nse = daily[daily["exchange"].astype(str).str.upper().eq("NSE")].copy()
    nse["score"] = pd.to_numeric(nse.get("score"), errors="coerce").fillna(0)
    nse["volume_ratio"] = pd.to_numeric(nse["volume_ratio"], errors="coerce").fillna(0) if "volume_ratio" in nse.columns else 0.0
    nse["price"] = pd.to_numeric(nse.get("price"), errors="coerce").fillna(0)
    nse["intraday_priority"] = (
        pd.to_numeric(nse.get("research_score", nse["score"]), errors="coerce").fillna(0) * 0.5
        + nse["score"] * 0.5
        + nse["volume_ratio"].clip(0, 5) * 3
        + pd.to_numeric(nse["breakout20"] if "breakout20" in nse.columns else pd.Series(0, index=nse.index), errors="coerce").fillna(0) * 5
        + pd.to_numeric(nse["trend_up"] if "trend_up" in nse.columns else pd.Series(0, index=nse.index), errors="coerce").fillna(0) * 5
    )
    nse = nse[nse["price"] > 0].drop_duplicates("symbol").copy()
    if "company_name" not in nse.columns:
        nse["company_name"] = nse["symbol"].astype(str)
    nse["company_name"] = nse["company_name"].fillna("").astype(str).str.strip()
    nse.loc[nse["company_name"].eq(""), "company_name"] = nse.loc[nse["company_name"].eq(""), "symbol"].astype(str)
    company_names = dict(zip(nse["symbol"].astype(str), nse["company_name"].astype(str)))
    nse = nse.sort_values(["intraday_priority", "score", "volume_ratio"], ascending=False).head(MAX_SYMBOLS)

    now = pd.Timestamp.now(tz=IST)
    market_open = now.weekday() < 5 and time(9, 15) <= now.time() < time(15, 30)
    left, right = st.columns([3, 1])
    left.metric("Market session", "OPEN" if market_open else "CLOSED / OUTSIDE HOURS")
    right.metric("Live freshness limit", f"{MAX_LIVE_AGE_MINUTES} min")
    st.warning(
        "Data source: Yahoo Finance public chart endpoint (unofficial). It may be delayed, rate-limited or unavailable; "
        "it is not an exchange-direct feed and is not guaranteed real-time. Only candles no more than 5 minutes old "
        "can produce a LONG SETUP. Verify prices independently before any decision."
    )
    st.caption("Live results auto-refresh every 60 seconds while this page is open.")
    st.caption(f"Current app time: {now.strftime('%d %b %Y, %H:%M:%S IST')} · Daily scan date: {progress.get('scan_date', 'unknown')} · Shortlisted strong NSE candidates: {len(nse)} / maximum {MAX_SYMBOLS}")
    
    if nse.empty:
        st.info("No NSE candidates are available from the latest valid scan.")
        st.stop()
    
    if not market_open:
        st.info("NSE is closed. Historical candles are intentionally hidden here so yesterday's prices cannot look like today's intraday opportunities.")
        st.caption("The next intraday scan will run only during the NSE cash-market session. No trade signals are issued outside market hours.")
        st.stop()
    
    rows = []
    failures = []
    with st.spinner(f"Checking live 1-minute candles for only {len(nse)} shortlisted NSE candidates..."):
        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
            futures = {pool.submit(cached_intraday, str(row.symbol)): str(row.symbol) for row in nse.itertuples()}
            for future in concurrent.futures.as_completed(futures):
                symbol = futures[future]
                try:
                    bars, meta = future.result()
                    result = evaluate_live_setup(bars, pd.Timestamp.now(tz=IST))
                    result["symbol"] = symbol
                    result["company_name"] = company_names.get(symbol, symbol)
                    result["feed_time"] = meta.get("last_bar_time")
                    result["source"] = meta.get("provider")
                    result["bars_received"] = len(bars) if bars is not None else 0
                    rows.append(result)
                except Exception as exc:
                    failures.append({"symbol": symbol, "reason": str(exc)})
    
    results = pd.DataFrame(rows)
    if results.empty:
        st.error("The public intraday feed did not return usable data for any candidate.")
        if failures:
            st.dataframe(pd.DataFrame(failures), width="stretch", hide_index=True)
        st.stop()
    
    status_order = {"LONG SETUP": 0, "WATCH": 1, "WAIT": 2, "STALE": 3, "NO LIVE DATA": 4, "NO DATA": 5}
    results["_order"] = results.status.map(status_order).fillna(9)
    results = results.sort_values(["_order", "score", "volume_ratio"], ascending=[True, False, False]).drop(columns="_order")
    setups = results[results.status.eq("LONG SETUP")]
    
    st.subheader(f"Current-session intraday checks · {len(results)} NSE symbols checked")
    st.caption("Only current-session completed candles are evaluated. Stale, missing or unconfirmed data cannot become a LONG SETUP.")
    if setups.empty and market_open:
        st.info("No stock currently meets every entry condition. This is intentional: the scanner will show WATCH rather than force a trade.")
    else:
        st.success(f"{len(setups)} candidate(s) currently pass the live strategy checks. These are research signals, not orders.")
    
    columns = ["company_name", "symbol", "status", "score", "research_score", "research_stars", "market_regime", "relative_strength", "price", "vwap", "opening_high", "volume_ratio", "entry", "stop_loss", "target1", "target2", "target3", "age_min", "feed_time", "reason"]
    st.dataframe(results[[column for column in columns if column in results.columns]], width="stretch", hide_index=True)
    
    st.subheader("Top 10 shortlist · quality filters")
    st.caption("Daily shortlist requires score ≥55, target-1 reward/risk ≥1.5R and RSI ≤75 where available. Live VWAP, opening-range, EMA, volume and freshness checks must still pass. A high score is not a guaranteed return.")
    st.subheader("Strategy rules")
    st.markdown(
        "- **VWAP:** price must be above session VWAP.\n"
        "- **Opening range:** wait for the first 15 minutes; price must break above its high.\n"
        "- **Trend:** EMA 9 must be above EMA 20.\n"
        "- **Volume:** latest completed 1-minute volume must be at least 1.5× the prior 20-bar average.\n"
        "- **Risk:** ATR-based stop with 1R / 2R / 3R reference targets. No short-selling signals."
    )
    
    if not setups.empty:
        pick = st.selectbox("Select a confirmed paper-trade candidate", setups.symbol.tolist(), format_func=lambda code: f"{company_names.get(str(code), str(code))} ({code})")
        selected = setups[setups.symbol.eq(pick)].iloc[0]
        a, b, c, d, e = st.columns(5)
        a.metric("Entry reference", f"₹{selected.entry:,.2f}")
        b.metric("Stop loss", f"₹{selected.stop_loss:,.2f}")
        c.metric("Target 1", f"₹{selected.target1:,.2f}")
        d.metric("Target 2", f"₹{selected.target2:,.2f}")
        e.metric("Target 3", f"₹{selected.target3:,.2f}")
        if st.button("Add selected setup to Trade Monitor (paper only)"):
            trades = load_saved_trades()
            entry = float(selected.entry)
            if any(t.get("symbol") == pick and t.get("exchange") == "NSE" and float(t.get("entry", 0)) == entry for t in trades):
                st.info("This exact entry is already in the Trade Monitor.")
            else:
                snap = update_trade_status(entry, float(selected.stop_loss), [float(selected.target1), float(selected.target2), float(selected.target3)], entry, remaining_qty=1)
                trades.insert(0, {
                    "symbol": pick, "exchange": "NSE", "entry": entry,
                    "stop_loss": float(selected.stop_loss), "target1": float(selected.target1),
                    "target2": float(selected.target2), "target3": float(selected.target3),
                    "ltp": entry, "quantity": 1, "source": "Live Intraday Strategy", **snap,
                })
                save_trade_rows(trades)
                st.success("Paper setup added to the shared Trade Monitor.")
    
    if failures:
        with st.expander(f"Feed errors ({len(failures)})"):
            st.dataframe(pd.DataFrame(failures), width="stretch", hide_index=True)
    
    st.caption("A LONG SETUP is valid only while the candle age remains within the 5-minute freshness gate and all conditions remain aligned. Refresh to recalculate. Public-feed timestamps and prices may differ from the exchange or broker terminal.")
    

render_live_suggestions()
