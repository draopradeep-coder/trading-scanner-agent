import streamlit as st
from ui_theme import apply_theme

st.set_page_config(page_title="TraderPrp", page_icon="📈", layout="wide")
apply_theme()

st.title("Historical Strategy Backtest")
st.caption("Research-only historical testing for NSE/BSE cash equities.")

st.info(
    "The previous backtest page depended on Yahoo Finance for five-year "
    "per-stock price history. That data source has been removed to honor the "
    "official-exchange-only requirement. This page is temporarily paused while "
    "a complete multi-year NSE/BSE official archive store is built and validated."
)

st.markdown(
    """
    **Data-source policy**

    - Scanner prices: official NSE CM-UDiFF and BSE CM-UDiFF daily bhavcopy files
    - Benchmark history: official NSE Indices historical data
    - No Yahoo Finance fallback is permitted
    - The backtest will be re-enabled only when its historical coverage can be
      validated without substituting third-party price feeds
    """
)
