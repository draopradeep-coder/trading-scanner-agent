"""Conservative live intraday setup evaluator for NSE cash equities."""
from datetime import time

import pandas as pd

IST = "Asia/Kolkata"
MAX_LIVE_AGE_MINUTES = 5


def evaluate_live_setup(bars, now, max_age_minutes=MAX_LIVE_AGE_MINUTES):
    """Evaluate completed current-session candles; stale, malformed or weak data cannot signal."""
    if bars is None or not isinstance(bars, pd.DataFrame) or bars.empty:
        return {"status": "NO DATA", "reason": "No intraday candles received."}
    required = {"Open", "High", "Low", "Close", "Volume"}
    if not required.issubset(bars.columns):
        return {"status": "NO DATA", "reason": "OHLCV columns are incomplete."}
    if bars.index.tz is None or not hasattr(now, "tzinfo") or now.tzinfo is None:
        return {"status": "NO DATA", "reason": "Candle timestamps must include a timezone."}

    now = now.tz_convert(IST) if hasattr(now, "tz_convert") else pd.Timestamp(now).tz_convert(IST)
    if now.weekday() >= 5 or now.time() < time(9, 15) or now.time() >= time(15, 30):
        return {"status": "OUTSIDE SESSION", "reason": "NSE cash-market session is closed; no intraday setup can be issued."}
    frame = bars.copy()
    frame = frame[~frame.index.duplicated(keep="last")].sort_index()
    for col in required:
        frame[col] = pd.to_numeric(frame[col], errors="coerce")
    frame = frame.dropna(subset=list(required))
    frame = frame[(frame["Open"] > 0) & (frame["High"] >= frame[["Open", "Close", "Low"]].max(axis=1))]
    frame = frame[frame["Low"] <= frame[["Open", "Close", "High"]].min(axis=1)]
    frame = frame[frame["Volume"] >= 0]
    session = frame[frame.index.date == now.date()].between_time("09:15", "15:30").copy()
    # A timestamp labels the start of a one-minute candle; only completed bars are usable.
    session = session[session.index + pd.Timedelta(minutes=1) <= now]
    if session.empty:
        return {"status": "NO LIVE DATA", "reason": "No completed candles for today's session."}

    last_time = session.index[-1]
    age = max(0.0, (now - (last_time + pd.Timedelta(minutes=1))).total_seconds() / 60.0)
    if age > max_age_minutes:
        return {
            "status": "STALE", "last_time": last_time, "age_min": round(age, 1),
            "reason": f"Latest completed candle is {age:.1f} minutes old; live setup blocked.",
        }
    if len(session) < 30:
        return {
            "status": "WAIT", "last_time": last_time, "age_min": round(age, 1),
            "reason": "Waiting for at least 30 completed one-minute candles.",
        }

    opening = session.between_time("09:15", "09:29")
    if len(opening) < 10 or now.time() < time(9, 30):
        return {
            "status": "WAIT", "last_time": last_time, "age_min": round(age, 1),
            "reason": "15-minute opening range is not complete yet.",
        }

    close, high, low, volume = session.Close, session.High, session.Low, session.Volume
    typical = (high + low + close) / 3.0
    total_volume = float(volume.sum())
    if total_volume <= 0:
        return {"status": "NO DATA", "reason": "No traded volume in the current session."}
    vwap = float((typical * volume).sum() / total_volume)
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
        (25 if above_vwap else 0) + (20 if trend_up else 0)
        + (25 if breakout else 0) + (20 if volume_confirmed else 0)
        + (10 if bullish_candle else 0)
    )
    actionable = above_vwap and trend_up and breakout and volume_confirmed and score >= 80 and atr > 0
    stop = max(opening_low, price - 1.2 * atr)
    if stop >= price:
        stop = price - 1.2 * atr
    risk = price - stop
    if risk <= 0:
        return {"status": "WAIT", "reason": "Unable to calculate a valid positive-risk stop."}
    return {
        "status": "LONG SETUP" if actionable else "WATCH",
        "score": int(score), "price": round(price, 2), "vwap": round(vwap, 2),
        "ema9": round(ema9, 2), "ema20": round(ema20, 2),
        "opening_high": round(opening_high, 2), "opening_low": round(opening_low, 2),
        "volume_ratio": round(volume_ratio, 2), "entry": round(price, 2),
        "stop_loss": round(stop, 2), "target1": round(price + risk, 2),
        "target2": round(price + 2 * risk, 2), "target3": round(price + 3 * risk, 2),
        "last_time": last_time, "age_min": round(age, 1),
        "reason": "VWAP, EMA trend, opening-range breakout and relative volume aligned."
        if actionable else "Wait: all entry confirmations are not aligned.",
    }
