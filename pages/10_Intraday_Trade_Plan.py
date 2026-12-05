import concurrent.futures
from datetime import time

import pandas as pd
import streamlit as st

from public_intraday_feed import fetch_intraday_bars
from trade_plan_helpers import load_trade_plan_candidates
from trade_management import update_trade_status
from trade_monitor_store import load_saved_trades, save_trade_rows

st.set_page_config(page_title="TraderPrp | Live Intraday Suggestions", page_icon="⚡", layout="wide")
st.title("⚡ Live Intraday Strategy Suggestions")
st.caption("NSE cash equities · 1-minute candles · VWAP + 15-minute opening range breakout + EMA trend + volume confirmation")

IST = "Asia/Kolkata"
MAX_LIVE_AGE_MINUTES = 5
MAX_SYMBOLS = 20


@st.cache_data(ttl=45, show_spinner=False)
def cached_intraday(symbol):
    return fetch_intraday_bars(symbol, "NSE")


def evaluate_live_setup(bars, now):
    """Evaluate only today's completed regular-session candles; stale bars cannot trigger a setup."""
    if bars is None or bars.empty:
        return {"status": "NO DATA", "reason": "No intraday candles received."}
    session = bars[bars.index.date == now.date()].between_time("09:15", "15:30").copy()
    if not session.empty:
        session = session[session.index + pd.Timedelta(minutes=1) <= now]
    if session.empty:
        return {"status": "NO LIVE DATA", "reason": "No completed candles for today's session."}

    last_time = session.index[-1]
    age = max(0.0, (now - last_time).total_seconds() / 60.0)
    if age > MAX_LIVE_AGE_MINUTES:
        return {
            "status": "STALE",
            "last_time": last_time,
            "age_min": round(age, 1),
            "reason": f"Latest candle is {age:.1f} minutes old; live setup blocked.",
        }

    if len(session) < 30:
        return {
            "status": "WAIT",
            "last_time": last_time,
            "age_min": round(age, 1),
            "reason": "Waiting for at least 30 completed one-minute candles.",
        }

    opening = session.between_time("09:15", "09:29")
    if len(opening) < 10 or now.time() < time(9, 30):
        return {
            "status": "WAIT",
            "last_time": last_time,
            "age_min": round(age, 1),
            "reason": "15-minute opening range is not complete yet.",
        }

    close, high, low, volume = session.Close, session.High, session.Low, session.Volume
    typical = (high + low + close) / 3.0
    vwap = float((typical * volume).sum() / max(float(volume.sum()), 1.0))
    ema9 = float(close.ewm(span=9, adjust=False).mean().iloc[-1])
    ema20 = float(close.ewm(span=20, adjust=False).mean().iloc[-1])
    prior_volume = volume.iloc[-21:-1]
    average_volume = float(prior_volume.mean()) if len(prior_volume) else 0.0
    volume_ratio = float(volume.iloc[-1] / average_volume) if average_volume > 0 else 0.0
    price = float(close.iloc[-1])
    opening_high = float(opening.High.max())
    opening_low = float(opening.Low.min())
    true_range = pd.concat(
        [high - low, (high - close.shift()).abs(), (low - close.shift()).abs()], axis=1
    ).max(axis=1)
    atr = float(true_range.tail(14).mean())
    above_vwap = price > vwap
    trend_up = ema9 > ema20
    breakout = price > opening_high
    volume_confirmed = volume_ratio >= 1.5
    bullish_candle = price > float(session.Open.iloc[-1])
    score = (
        (25 if above_vwap else 0)
        + (20 if trend_up else 0)
        + (25 if breakout else 0)
        + (20 if volume_confirmed else 0)
        + (10 if bullish_candle else 0)
    )
    actionable = above_vwap and trend_up and breakout and volume_confirmed and score >= 80 and atr > 0
    stop = max(opening_low, price - 1.2 * atr)
    if stop >= price:
        stop = price - 1.2 * atr
    risk = price - stop
    return {
        "status": "LONG SETUP" if actionable else "WATCH",
        "score": int(score),
        "price": round(price, 2),
        "vwap": round(vwap, 2),
        "ema9": round(ema9, 2),
        "ema20": round(ema20, 2),
        "opening_high": round(opening_high, 2),
        "opening_low": round(opening_low, 2),
        "volume_ratio": round(volume_ratio, 2),
        "entry": round(price, 2),
        "stop_loss": round(stop, 2),
        "target1": round(price + risk, 2),
        "target2": round(price + 2 * risk, 2),
        "target3": round(price + 3 * risk, 2),
        "last_time": last_time,
        "age_min": round(age, 1),
        "reason": "VWAP, EMA trend, opening-range breakout and relative volume aligned."
        if actionable else "Wait: all four confirmations are not aligned.",
    }


progress, daily, error = load_trade_plan_candidates(500, 40, min_rr=0.0, max_rsi=100)
if error:
    st.error(error)
    st.info("The live intraday shortlist uses the latest valid exchange scan to select liquid NSE cash-equity candidates. No stale daily recommendations are shown.")
    st.stop()

nse = daily[daily["exchange"].astype(str).str.upper().eq("NSE")].copy()
nse["score"] = pd.to_numeric(nse.get("score"), errors="coerce").fillna(0)
nse["volume_ratio"] = pd.to_numeric(nse.get("volume_ratio"), errors="coerce").fillna(0)
nse["price"] = pd.to_numeric(nse.get("price"), errors="coerce").fillna(0)
nse["intraday_priority"] = nse["score"] + nse["volume_ratio"].clip(0, 5) * 3
nse = nse[nse["price"] > 0].sort_values("intraday_priority", ascending=False).drop_duplicates("symbol").head(MAX_SYMBOLS)

now = pd.Timestamp.now(tz=IST)
market_open = now.weekday() < 5 and time(9, 15) <= now.time() <= time(15, 30)
left, right = st.columns([3, 1])
left.metric("Market session", "OPEN" if market_open else "CLOSED / OUTSIDE HOURS")
right.metric("Live freshness limit", f"{MAX_LIVE_AGE_MINUTES} min")
st.warning(
    "Data source: Yahoo Finance public chart endpoint (unofficial). It may be delayed, rate-limited or unavailable; "
    "it is not an exchange-direct feed and is not guaranteed real-time. Only candles no more than 5 minutes old "
    "can produce a LONG SETUP. Verify prices independently before any decision."
)
st.caption(f"Current app time: {now.strftime('%d %b %Y, %H:%M:%S IST')} · Daily scan date: {progress.get('scan_date', 'unknown')} · Live symbols checked: up to {len(nse)}")

refresh = st.button("↻ Refresh live intraday suggestions", type="primary", width="stretch")
if refresh:
    cached_intraday.clear()

if nse.empty:
    st.info("No NSE candidates are available from the latest valid scan.")
    st.stop()

if not market_open:
    st.info("The NSE cash market is currently closed. The page will not turn old candles into live trade suggestions. Reopen this page during market hours and refresh.")
    st.stop()

rows = []
failures = []
with st.spinner(f"Checking live 1-minute candles for {len(nse)} NSE candidates..."):
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
        futures = {pool.submit(cached_intraday, str(row.symbol)): str(row.symbol) for row in nse.itertuples()}
        for future in concurrent.futures.as_completed(futures):
            symbol = futures[future]
            try:
                bars, meta = future.result()
                result = evaluate_live_setup(bars, pd.Timestamp.now(tz=IST))
                result["symbol"] = symbol
                result["feed_time"] = meta.get("last_bar_time")
                result["source"] = meta.get("provider")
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

st.subheader("Live strategy shortlist")
if setups.empty:
    st.info("No stock currently meets every entry condition. This is intentional: the scanner will show WATCH rather than force a trade.")
else:
    st.success(f"{len(setups)} candidate(s) currently pass the live strategy checks. These are research signals, not orders.")

columns = ["symbol", "status", "score", "price", "vwap", "opening_high", "volume_ratio", "entry", "stop_loss", "target1", "target2", "target3", "age_min", "feed_time", "reason"]
st.dataframe(results[[column for column in columns if column in results.columns]], width="stretch", hide_index=True)

st.subheader("Strategy rules")
st.markdown(
    "- **VWAP:** price must be above session VWAP.\n"
    "- **Opening range:** wait for the first 15 minutes; price must break above its high.\n"
    "- **Trend:** EMA 9 must be above EMA 20.\n"
    "- **Volume:** latest completed 1-minute volume must be at least 1.5× the prior 20-bar average.\n"
    "- **Risk:** ATR-based stop with 1R / 2R / 3R reference targets. No short-selling signals."
)

if not setups.empty:
    pick = st.selectbox("Select a confirmed paper-trade candidate", setups.symbol.tolist())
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
