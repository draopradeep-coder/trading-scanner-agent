"""Official-data intraday watchlist.

The exchange EOD scanner can rank next-session candidates, but it cannot
manufacture live candles. Until an exchange-authorized intraday feed is
configured, this page intentionally does not emit live entry signals.
"""
import pandas as pd
import streamlit as st

from ui_theme import apply_theme
from trade_plan_helpers import load_trade_plan_candidates
from scanner_engine import refresh_remote_progress_cache
from latest_scan_request import request_latest_scan

st.set_page_config(page_title="TraderPrp | Intraday Watchlist", page_icon="⚡", layout="wide")
apply_theme()
st.title("⚡ Intraday Watchlist")
st.caption("NSE/BSE cash equities · official exchange EOD data · next-session research shortlist")

action_col, reload_col = st.columns(2)
if action_col.button("⚡ Get Latest Suggestions", type="primary", width="stretch"):
    ok, message = request_latest_scan()
    if ok:
        st.success(message)
    else:
        st.error(message)
if reload_col.button("↻ Reload Published Suggestions", width="stretch"):
    refresh_remote_progress_cache()
    st.rerun()

st.warning(
    "Live intraday signals are temporarily disabled. The previous 1-minute candle "
    "adapter used Yahoo Finance's unofficial public endpoint, which does not meet "
    "TraderPrp's official NSE/BSE-only data requirement. No unofficial quote feed "
    "will be presented as exchange data."
)
st.info(
    "This page shows an EOD-derived watchlist only. It is not a live entry signal: "
    "VWAP, opening-range breakout, live volume confirmation and current-session "
    "candle freshness require an authorized intraday data source."
)

progress, daily, error = load_trade_plan_candidates(5000, 55, min_rr=1.5, max_rsi=75)
if error:
    st.error(error)
    st.stop()

if daily.empty:
    st.info("No candidates passed the current daily quality filters. No recommendations are forced.")
    st.stop()

frame = daily.copy()
for col in ("score", "research_score", "volume_ratio", "price", "entry", "stop_loss", "target1", "target2", "target3"):
    if col in frame.columns:
        frame[col] = pd.to_numeric(frame[col], errors="coerce")

if "research_score" not in frame.columns:
    frame["research_score"] = frame.get("score", 0)
if "score" not in frame.columns:
    frame["score"] = 0
if "volume_ratio" not in frame.columns:
    frame["volume_ratio"] = 0

frame = frame.sort_values(
    ["research_score", "score", "volume_ratio"],
    ascending=False,
    na_position="last",
).drop_duplicates(["exchange", "symbol"]).head(10)

st.metric("Next-session watchlist", len(frame))
st.caption(
    f"Official scan date: {progress.get('scan_date', 'unknown')} · "
    "Daily filters: score ≥55, target-1 reward/risk ≥1.5R and RSI ≤75 where available."
)

columns = [
    "company_name", "symbol", "exchange", "price", "change_pct",
    "research_score", "research_stars", "score", "market_regime",
    "relative_strength", "volume_ratio", "entry", "stop_loss",
    "target1", "target2", "target3", "entry_research", "research_flags",
]
available = [col for col in columns if col in frame.columns]
st.dataframe(frame[available], width="stretch", hide_index=True)

st.subheader("How to use this list")
st.markdown(
    "- Treat these as **stocks to monitor**, not confirmed intraday trades.\n"
    "- Recheck the opening range, VWAP, trend and volume using a valid live exchange feed.\n"
    "- Do not use the EOD entry/stop/targets as live market orders.\n"
    "- Fewer than 10 rows is valid when fewer stocks pass the filters."
)
st.caption(
    "Research scores are heuristic ranking aids, not win probabilities. "
    "The official EOD snapshot does not contain live session behaviour or "
    "benchmark/sector intraday correlations."
)
