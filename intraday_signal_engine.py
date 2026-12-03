"""Intraday cash-equity signal engine for caller-supplied completed OHLCV bars."""
import numpy as np
import pandas as pd


def scan_intraday_bars(bars, min_bars=30):
    """Analyze completed bars only. This function does not fetch market data."""
    if bars is None or len(bars) < min_bars:
        return {"status": "insufficient_data", "reason": f"Need at least {min_bars} bars"}
    df = bars.copy()
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    if "Date" in df.columns:
        df = df.set_index("Date")
    df = df.sort_index()
    if not isinstance(df.index, pd.DatetimeIndex):
        return {"status": "invalid_data", "reason": "A valid DatetimeIndex or Date column is required"}
    required = ["Open", "High", "Low", "Close", "Volume"]
    for column in required:
        if column not in df.columns:
            return {"status": "invalid_data", "reason": f"Missing {column}"}
        df[column] = pd.to_numeric(df[column], errors="coerce")
    df = df.dropna(subset=required)
    if len(df) < min_bars:
        return {"status": "invalid_data", "reason": "Too few valid OHLCV bars after cleaning"}
    prices = df[["Open", "High", "Low", "Close"]]
    if (prices <= 0).any().any() or (df["Volume"] < 0).any():
        return {"status": "invalid_data", "reason": "OHLC prices must be positive and volume non-negative"}
    if (df["High"] < df[["Open", "Low", "Close"]].max(axis=1)).any() or (df["Low"] > df[["Open", "High", "Close"]].min(axis=1)).any():
        return {"status": "invalid_data", "reason": "Inconsistent OHLC candle: High/Low do not contain Open and Close"}
    total_volume = float(df["Volume"].sum())
    if total_volume <= 0:
        return {"status": "invalid_data", "reason": "VWAP cannot be calculated because total volume is zero"}

    close, high, low, volume = df.Close, df.High, df.Low, df.Volume
    typical_price = (high + low + close) / 3.0
    session_key = pd.Series(df.index.date, index=df.index)
    cumulative_pv = (typical_price * volume).groupby(session_key).cumsum()
    cumulative_volume = volume.groupby(session_key).cumsum().replace(0, np.nan)
    vwap_series = cumulative_pv / cumulative_volume
    ema9 = close.ewm(span=9, adjust=False).mean()
    ema20 = close.ewm(span=20, adjust=False).mean()
    true_range = pd.concat(
        [high - low, (high - close.shift()).abs(), (low - close.shift()).abs()], axis=1
    ).max(axis=1)
    atr = true_range.rolling(14).mean()
    prior_volume = volume.iloc[-21:-1] if len(df) > 21 else volume.iloc[:-1]
    average_volume = float(prior_volume.mean()) if len(prior_volume) else 0.0
    volume_ratio = float(volume.iloc[-1] / average_volume) if average_volume > 0 else 0.0

    price = float(close.iloc[-1])
    vwap = float(vwap_series.iloc[-1])
    ema9_last, ema20_last = float(ema9.iloc[-1]), float(ema20.iloc[-1])
    atr_value = float(atr.iloc[-1]) if np.isfinite(atr.iloc[-1]) else float(true_range.mean())
    score = (
        (25 if price > vwap else 0)
        + (25 if ema9_last > ema20_last else 0)
        + (20 if price > float(high.iloc[-2]) else 0)
        + (15 if volume_ratio >= 1.5 else 0)
        + (15 if price > float(df.Open.iloc[-1]) else 0)
    )
    signal = "LONG" if score >= 60 and price > vwap and ema9_last > ema20_last else "WATCH"
    stop = price - 1.2 * atr_value if atr_value > 0 else None
    risk = price - stop if stop is not None else None
    return {
        "status": "analyzed", "signal": signal, "score": int(score),
        "price": round(price, 2), "vwap": round(vwap, 2),
        "ema9": round(ema9_last, 2), "ema20": round(ema20_last, 2),
        "atr14": round(atr_value, 2), "volume_ratio": round(volume_ratio, 2),
        "entry": round(price, 2), "stop_loss": round(stop, 2) if stop is not None else None,
        "target1": round(price + risk, 2) if risk else None,
        "target2": round(price + 2 * risk, 2) if risk else None,
        "target3": round(price + 3 * risk, 2) if risk else None,
        "warnings": [
            "Uses supplied completed bars only; no broker/live feed is connected",
            "Signals are indicative and require paper validation; score is not a win probability",
        ],
    }
