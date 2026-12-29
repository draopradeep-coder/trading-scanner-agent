"""Leakage-aware walk-forward backtest for the official-EOD swing rules.

Signals are formed only from completed daily bars. Simulated entry is the next
available session open. The stop and 2R target are fixed from the signal close.
If a daily bar touches both stop and target, stop is assumed first (conservative).
This is a research harness, not a live execution simulator.
"""
from __future__ import annotations

import math
import numpy as np
import pandas as pd


def _simulate_exit(frame: pd.DataFrame, entry_index: int, entry: float,
                   stop: float, target: float, max_holding_sessions: int):
    """Return (exit_index, exit_price, reason); resolve same-bar ambiguity conservatively."""
    if entry_index >= len(frame):
        return None
    end = min(len(frame), entry_index + max(1, int(max_holding_sessions)))
    for index in range(entry_index, end):
        bar = frame.iloc[index]
        open_price = float(bar["Open"])
        low = float(bar["Low"])
        high = float(bar["High"])
        if open_price <= stop:
            return index, open_price, "gap through stop"
        if open_price >= target:
            return index, open_price, "gap through target"
        stop_hit = low <= stop
        target_hit = high >= target
        if stop_hit:
            return index, stop, "stop (stop-first ambiguity rule)"
        if target_hit:
            return index, target, "2R target"
    exit_index = end - 1
    return exit_index, float(frame.iloc[exit_index]["Close"]), "time exit"


def _indicators(frame: pd.DataFrame) -> pd.DataFrame:
    data = frame.copy().sort_values("Date").reset_index(drop=True)
    for field in ("Open", "High", "Low", "Close", "Volume"):
        data[field] = pd.to_numeric(data[field], errors="coerce")
    data = data.dropna(subset=["Open", "High", "Low", "Close", "Volume"])
    close = data["Close"]
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = -delta.clip(upper=0).rolling(14).mean()
    rs = gain / loss.replace(0, np.nan)
    data["rsi"] = (100 - 100 / (1 + rs)).mask((loss == 0) & (gain > 0), 100)
    data["rsi"] = data["rsi"].mask((loss == 0) & (gain == 0), 50)
    previous = close.shift(1)
    true_range = pd.concat([
        data["High"] - data["Low"],
        (data["High"] - previous).abs(),
        (data["Low"] - previous).abs(),
    ], axis=1).max(axis=1)
    data["atr"] = true_range.rolling(14, min_periods=1).mean()
    data["sma20"] = close.rolling(20).mean()
    data["sma50"] = close.rolling(50).mean()
    data["avg_volume"] = data["Volume"].rolling(20, min_periods=1).mean()
    data["prior_high20"] = data["High"].shift(1).rolling(20).max()
    data["volume_ratio"] = data["Volume"] / data["avg_volume"].replace(0, np.nan)
    data["score"] = (
        (close > data["sma20"]).astype(int) * 25
        + (data["sma20"] > data["sma50"]).astype(int) * 25
        + (close > data["prior_high20"]).astype(int) * 20
        + (data["volume_ratio"] >= 1.5).astype(int) * 15
        + data["rsi"].between(50, 70).astype(int) * 15
    )
    return data


def walk_forward_swing_backtest(market_history: dict[str, pd.DataFrame],
                                min_score: int = 40,
                                max_rsi: float = 75.0,
                                max_holding_sessions: int = 5) -> dict:
    """Backtest the scanner's swing eligibility on official OHLCV history.

    Eligibility mirrors the current Swing Trade Plan loader: scanner score
    >= min_score, valid long-side levels, target-2 >= 1.5R, and RSI <= max_rsi
    when RSI is available. Signals use only completed bars. If the next open
    has already crossed the planned stop or target, the setup is skipped as
    invalidated/missed rather than inventing an entry at an already-triggered
    level. Positions do not overlap within a security.
    """
    trades = []
    for key, raw in market_history.items():
        if not isinstance(raw, pd.DataFrame) or raw.empty:
            continue
        required = {"Date", "Open", "High", "Low", "Close", "Volume"}
        if not required.issubset(raw.columns):
            continue
        data = _indicators(raw)
        next_available_index = 0
        for signal_index in range(50, len(data) - 1):
            if signal_index < next_available_index:
                continue
            signal = data.iloc[signal_index]
            price = float(signal["Close"])
            atr = float(signal["atr"])
            sma20 = float(signal["sma20"])
            sma50 = float(signal["sma50"])
            rsi = float(signal["rsi"]) if pd.notna(signal["rsi"]) else 50.0
            score = int(signal["score"])
            if not all(math.isfinite(v) for v in (price, atr, sma20, sma50, rsi)):
                continue
            if atr <= 0 or score < min_score:
                continue
            if pd.notna(signal["rsi"]) and rsi > max_rsi:
                continue

            stop_distance = 1.5 * atr
            stop = price - stop_distance
            target = price + 2 * stop_distance
            # The app's target-2 filter is at least 1.5R. Its planned levels
            # are 1R/2R/3R from the signal close, so this condition is explicit.
            if (target - price) / stop_distance < 1.5:
                continue
            entry_index = signal_index + 1
            entry = float(data.iloc[entry_index]["Open"])
            if not math.isfinite(entry) or entry <= 0:
                continue
            # Do not count a trade when the market opens beyond the planned
            # stop (invalidated) or beyond the target (missed before entry).
            if entry <= stop or entry >= target:
                continue
            exit_result = _simulate_exit(
                data, entry_index, entry, stop, target, max_holding_sessions
            )
            if exit_result is None:
                continue
            exit_index, exit_price, reason = exit_result
            risk_at_entry = entry - stop
            if risk_at_entry <= 0:
                continue
            r_multiple = (exit_price - entry) / risk_at_entry
            exit_bar = data.iloc[exit_index]
            previous_close = (
                float(data.iloc[exit_index - 1]["Close"]) if exit_index > 0 else float("nan")
            )
            entry_gap_pct = (entry / price - 1.0) * 100.0
            exit_open = float(exit_bar["Open"])
            exit_open_gap_pct = (
                (exit_open / previous_close - 1.0) * 100.0
                if math.isfinite(previous_close) and previous_close > 0 else None
            )
            trades.append({
                "security": key,
                "exchange": str(key).split(":", 1)[0] if ":" in str(key) else "unknown",
                "series": str(signal.get("Series", "") or ""),
                "instrument_type": str(signal.get("InstrumentType", "") or ""),
                "isin": str(signal.get("ISIN", "") or ""),
                "signal_date": pd.Timestamp(signal["Date"]).date().isoformat(),
                "entry_date": pd.Timestamp(data.iloc[entry_index]["Date"]).date().isoformat(),
                "exit_date": pd.Timestamp(exit_bar["Date"]).date().isoformat(),
                "signal_close": round(price, 4),
                "entry": round(entry, 4),
                "entry_gap_pct": round(entry_gap_pct, 3),
                "entry_risk_pct": round((entry - stop) / entry * 100.0, 3),
                "stop": round(stop, 4),
                "target_2r": round(target, 4),
                "exit": round(exit_price, 4),
                "exit_open": round(exit_open, 4),
                "exit_previous_close": round(previous_close, 4) if math.isfinite(previous_close) else None,
                "exit_open_gap_pct": round(exit_open_gap_pct, 3) if exit_open_gap_pct is not None else None,
                "r_multiple": round(r_multiple, 4),
                "exit_reason": reason,
                "signal_score": score,
            })
            next_available_index = exit_index + 1

    trades.sort(key=lambda trade: (trade["exit_date"], trade["entry_date"], trade["security"]))
    values = [trade["r_multiple"] for trade in trades]
    wins = [value for value in values if value > 0]
    losses = [value for value in values if value < 0]
    equity = np.cumsum(values).tolist()
    peak = 0.0
    max_drawdown = 0.0
    for value in equity:
        peak = max(peak, value)
        max_drawdown = max(max_drawdown, peak - value)
    gross_profit = sum(wins)
    gross_loss = abs(sum(losses))
    return {
        "trade_count": len(trades),
        "win_rate_pct": round(len(wins) / len(values) * 100, 2) if values else None,
        "average_r": round(float(np.mean(values)), 4) if values else None,
        "profit_factor": round(gross_profit / gross_loss, 4) if gross_loss else (None if not wins else "infinite"),
        "max_drawdown_r": round(max_drawdown, 4),
        "drawdown_basis": "Chronological cumulative trade R across independently simulated securities; not portfolio capital drawdown",
        "total_r": round(sum(values), 4),
        "costs_included": False,
        "lookahead_policy": "Signal at completed close; enter next available session open",
        "same_bar_policy": "Stop assumed first if stop and target both touched",
        "trades": trades,
    }
