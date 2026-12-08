import streamlit as st
from ui_theme import apply_theme
import pandas as pd
from intraday_signal_engine import scan_intraday_bars

st.set_page_config(page_title="TraderPrp | Intraday Analyzer", page_icon="📊", layout="wide")

apply_theme()
st.title("📊 Intraday Analyzer")
st.caption("Analyze completed intraday OHLCV bars for NSE/BSE cash equities. No Yahoo feed, broker connection or live market feed is connected.")
st.warning("This tool requires you to supply intraday data as a CSV. It cannot create a live intraday signal from the daily bhavcopy scanner. Use completed bars only; never treat the score as a win probability.")

template = "Datetime,Open,High,Low,Close,Volume\n"
st.download_button("Download CSV template", template.encode("utf-8"), "TraderPrp_Intraday_OHLCV_Template.csv", "text/csv")
st.markdown("**Required columns:** Datetime, Open, High, Low, Close, Volume. Use one stock and one bar interval per file; timestamps should be chronological.")
with st.expander("Example CSV layout"):
    st.code("Datetime,Open,High,Low,Close,Volume\n2026-12-04 09:15,100,101,99.8,100.5,12000\n2026-12-04 09:20,100.5,102,100.2,101.8,18000", language="csv")

c1, c2 = st.columns(2)
symbol = c1.text_input("Stock symbol (optional)", placeholder="RELIANCE").strip().upper()
interval = c2.selectbox("Bar interval", ["1 minute", "3 minutes", "5 minutes", "10 minutes", "15 minutes", "30 minutes", "Other / unknown"], index=4)
uploaded = st.file_uploader("Upload intraday OHLCV CSV", type=["csv"], help="One symbol and one interval per file.")
if uploaded is not None:
    try:
        bars = pd.read_csv(uploaded)
        bars.columns = [str(c).strip() for c in bars.columns]
        lookup = {c.lower(): c for c in bars.columns}
        rename = {}
        for canonical in ["Open", "High", "Low", "Close", "Volume"]:
            if canonical.lower() in lookup:
                rename[lookup[canonical.lower()]] = canonical
        for time_name in ["Datetime", "Timestamp", "Date"]:
            if time_name.lower() in lookup:
                rename[lookup[time_name.lower()]] = "Datetime"
                break
        bars = bars.rename(columns=rename)
        if "Datetime" not in bars.columns:
            st.error("A Datetime, Timestamp or Date column is required.")
            st.stop()
        bars["Datetime"] = pd.to_datetime(bars["Datetime"], errors="coerce")
        invalid_time = int(bars["Datetime"].isna().sum())
        bars = bars.dropna(subset=["Datetime"]).drop_duplicates(subset=["Datetime"], keep="last").sort_values("Datetime").set_index("Datetime")
        missing = [x for x in ["Open", "High", "Low", "Close", "Volume"] if x not in bars.columns]
        if missing:
            st.error("Missing required OHLCV columns: " + ", ".join(missing))
            st.stop()
        st.caption(f"File checked · {len(bars):,} timestamped bars · {invalid_time:,} invalid timestamps removed · {bars.index.min()} to {bars.index.max()}")
        st.dataframe(bars.tail(10), use_container_width=True)
        result = scan_intraday_bars(bars)
        if result.get("status") == "analyzed":
            st.subheader(f"{symbol or 'Selected stock'} · {result['signal']}")
            a, b, c, d = st.columns(4)
            a.metric("Confluence score", f"{result['score']}/100")
            b.metric("Last completed close", f"₹{result['price']:.2f}")
            c.metric("VWAP", f"₹{result['vwap']:.2f}")
            d.metric("Volume vs average", f"{result['volume_ratio']:.2f}x")
            x, y, z = st.columns(3)
            x.metric("Reference entry", f"₹{result['entry']:.2f}")
            y.metric("Reference stop", f"₹{result['stop_loss']:.2f}" if result.get("stop_loss") is not None else "Unavailable")
            z.metric("Target 1", f"₹{result['target1']:.2f}" if result.get("target1") is not None else "Unavailable")
            st.write(f"EMA 9: ₹{result['ema9']:.2f} · EMA 20: ₹{result['ema20']:.2f} · ATR(14): ₹{result['atr14']:.2f}")
            st.info("LONG means indicator conditions aligned in the supplied completed bars; WATCH means wait. No short-selling instruction is generated.")
            for warning in result.get("warnings", []):
                st.caption("Note: " + warning)
            export = {"symbol": symbol, "interval": interval, **result}
            st.download_button("Download analysis result JSON", pd.Series(export).to_json(indent=2).encode("utf-8"), "TraderPrp_Intraday_Analysis.json", "application/json")
        else:
            st.error(result.get("reason", result.get("status", "Analysis unavailable")))
            st.info("The engine needs at least 30 valid completed bars with positive OHLC prices and non-negative volume.")
    except Exception as exc:
        st.error(f"CSV validation / analysis failed: {exc}")
else:
    st.info("Upload a completed-bar CSV to run the analyzer. The downloadable template shows the required column names.")
