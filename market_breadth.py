"""Market breadth calculated from official NSE/BSE daily bhavcopy history."""
import pandas as pd

from exchange_bhavcopy import load_exchange_history


def analyze_breadth(universe, batch_size=40, market_history=None):
    rows = universe.to_dict("records") if hasattr(universe, "to_dict") else list(universe)
    history = market_history if market_history is not None else load_exchange_history()
    results = []
    errors = []
    seen = set()
    for row in rows:
        symbol = str(row.get("symbol", "")).strip().upper().removesuffix(".NS").removesuffix(".BO")
        exchange = str(row.get("exchange", "NSE")).upper().strip()
        key = f"{exchange}:{symbol}"
        if not symbol or key in seen:
            continue
        seen.add(key)
        frame = history.get(key)
        if frame is None or frame.empty:
            continue
        close = pd.to_numeric(frame["Close"], errors="coerce").dropna()
        if len(close) < 55:
            continue
        price = float(close.iloc[-1])
        sma20 = float(close.rolling(20).mean().iloc[-1])
        sma50 = float(close.rolling(50).mean().iloc[-1])
        change = float(close.iloc[-1] - close.iloc[-2])
        results.append({
            "symbol": symbol, "exchange": exchange, "price": price,
            "sma20": sma20, "sma50": sma50,
            "above_sma20": price > sma20, "above_sma50": price > sma50,
            "change": change, "data_source": "Official NSE/BSE UDiFF bhavcopy",
        })
    return pd.DataFrame(results), errors
