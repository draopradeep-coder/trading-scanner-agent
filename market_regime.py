"""Market regime classifier using official NSE Indices historical data."""
from datetime import date, timedelta
import pandas as pd

from nifty_indices import fetch_index_history


def detect_market_regime():
    data = {}
    issues = []
    end = date.today()
    start = end - timedelta(days=180)
    for display_name, official_name in (("NIFTY 50", "NIFTY 50"), ("BANK NIFTY", "NIFTY BANK")):
        try:
            frame = fetch_index_history(official_name, start=start, end=end)
            close = pd.to_numeric(frame["Close"], errors="coerce").dropna()
            if len(close) < 55:
                issues.append(f"{display_name}: official index history has only {len(close)} sessions")
                continue
            data[display_name] = {
                "price": float(close.iloc[-1]),
                "sma20": float(close.rolling(20).mean().iloc[-1]),
                "sma50": float(close.rolling(50).mean().iloc[-1]),
                "sma50_prev": float(close.rolling(50).mean().iloc[-6]),
                "change20": float(close.iloc[-1] / close.iloc[-21] - 1),
                "data_source": "NSE Indices official historical data",
            }
        except Exception as exc:
            issues.append(f"{display_name}: {str(exc)[:160]}")

    if "NIFTY 50" not in data:
        return {
            "regime": "UNKNOWN", "details": data, "issues": issues,
            "message": "Official NIFTY 50 benchmark history unavailable; candidate gating disabled.",
        }
    nifty = data["NIFTY 50"]
    bullish = nifty["price"] > nifty["sma20"] > nifty["sma50"] and nifty["sma50"] > nifty["sma50_prev"]
    bearish = nifty["price"] < nifty["sma20"] < nifty["sma50"] and nifty["sma50"] < nifty["sma50_prev"]
    bank = data.get("BANK NIFTY")
    bank_bull = bool(bank and bank["price"] > bank["sma20"] > bank["sma50"])
    bank_bear = bool(bank and bank["price"] < bank["sma20"] < bank["sma50"])
    if bullish and (bank_bull or not bank):
        regime = "BULLISH"
    elif bearish and (bank_bear or not bank):
        regime = "BEARISH"
    else:
        regime = "SIDEWAYS / MIXED"
    return {
        "regime": regime, "details": data, "issues": issues,
        "message": "Classification uses official NSE Indices daily closes, 20/50-day averages and SMA50 direction. Bank Nifty is a confirmation, not a prediction.",
    }


def historical_regime_series(benchmark_close):
    # Each date uses only the current and prior benchmark closes.
    close = pd.to_numeric(benchmark_close, errors="coerce").dropna().sort_index()
    sma20 = close.rolling(20).mean()
    sma50 = close.rolling(50).mean()
    prev = sma50.shift(5)
    labels = []
    for i in range(len(close)):
        if i < 54 or pd.isna(sma50.iloc[i]) or pd.isna(prev.iloc[i]):
            labels.append("UNKNOWN")
            continue
        price = float(close.iloc[i])
        short = float(sma20.iloc[i])
        medium = float(sma50.iloc[i])
        old = float(prev.iloc[i])
        if price > short > medium and medium > old:
            labels.append("BULLISH")
        elif price < short < medium and medium < old:
            labels.append("BEARISH")
        else:
            labels.append("SIDEWAYS / MIXED")
    return pd.Series(labels, index=close.index)
