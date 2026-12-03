"""Sector rotation using official NSE Indices historical index closes."""
import time
import pandas as pd

from nifty_indices import fetch_index_history

SECTORS = {
    "Nifty Auto": "NIFTY AUTO",
    "Nifty Bank": "NIFTY BANK",
    "Nifty Financial Services": "NIFTY FINANCIAL SERVICES",
    "Nifty FMCG": "NIFTY FMCG",
    "Nifty IT": "NIFTY IT",
    "Nifty Media": "NIFTY MEDIA",
    "Nifty Metal": "NIFTY METAL",
    "Nifty Pharma": "NIFTY PHARMA",
    "Nifty Realty": "NIFTY REALTY",
    "Nifty Energy": "NIFTY ENERGY",
    "Nifty PSU Bank": "NIFTY PSU BANK",
    "Nifty Oil & Gas": "NIFTY OIL & GAS",
    "Nifty Consumer Durables": "NIFTY CONSUMER DURABLES",
    "Nifty Healthcare": "NIFTY HEALTHCARE",
}


def fetch_sector_rotation():
    rows = []
    errors = []
    for display_name, index_name in SECTORS.items():
        try:
            data = fetch_index_history(index_name)
            close = pd.to_numeric(data["Close"], errors="coerce").dropna()
            if len(close) < 55:
                raise ValueError(f"Only {len(close)} official daily closes; 55 required")
            latest = float(close.iloc[-1])
            return20 = (latest / float(close.iloc[-21]) - 1) * 100
            return50 = (latest / float(close.iloc[-51]) - 1) * 100
            sma20 = float(close.rolling(20).mean().iloc[-1])
            sma50 = float(close.rolling(50).mean().iloc[-1])
            rows.append({
                "sector": display_name, "index": index_name, "price": latest,
                "return_20d_pct": return20, "return_50d_pct": return50,
                "above_sma20": latest > sma20, "above_sma50": latest > sma50,
                "data_source": "Official NSE Indices historical data",
            })
        except Exception as exc:
            errors.append(f"{display_name}: {str(exc)[:160]}")
        time.sleep(0.35)

    frame = pd.DataFrame(rows)
    if not frame.empty:
        frame["rank"] = (
            frame["return_20d_pct"].rank(ascending=False)
            + frame["return_50d_pct"].rank(ascending=False)
        ) / 2
        frame = frame.sort_values("rank").reset_index(drop=True)
        frame["status"] = frame.apply(
            lambda row: "Leading"
            if row.return_20d_pct > 0 and row.return_50d_pct > 0
            and row.above_sma20 and row.above_sma50
            else "Improving" if row.return_20d_pct > 0 else "Weakening",
            axis=1,
        )
    return frame, errors
