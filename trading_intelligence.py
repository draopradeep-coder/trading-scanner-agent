"""Research-quality enrichment for official NSE/BSE EOD stock candidates.

This module deliberately uses only fields present in the verified daily OHLCV
snapshot. It does not infer live intraday sessions, institutional flows, DXY
correlations, or win probabilities from data that is not available.
"""

from statistics import median


def _number(value, default=0.0):
    try:
        number = float(value)
        return number if number == number and abs(number) != float("inf") else default
    except (TypeError, ValueError):
        return default


def market_regime(breadth_class):
    label = str(breadth_class or "—").strip().lower()
    if label == "positive":
        return "Positive breadth"
    if label == "negative":
        return "Negative breadth"
    if label == "mixed":
        return "Mixed breadth"
    return "Unclassified"


def enrich_research(rows, breadth_class="—", universe_median_change=None):
    """Add explainable 0-100 research scores without changing eligibility.

    The score is a ranking aid, not a probability or a promise of returns.
    All inputs are daily EOD fields already produced by snapshot_adapter.
    """
    rows = [dict(row) for row in rows]
    changes = [_number(row.get("Change %")) for row in rows
               if row.get("Change %") is not None]
    if universe_median_change is None:
        universe_median_change = median(changes) if changes else 0.0
    else:
        universe_median_change = _number(universe_median_change)
    regime = market_regime(breadth_class)

    for row in rows:
        trend = str(row.get("Trend", "")).upper() == "UP"
        breakout = bool(row.get("Breakout"))
        volume = _number(row.get("Volume ratio"))
        rsi = _number(row.get("RSI"), 50.0)
        rr = _number(row.get("Risk/reward"))
        price = _number(row.get("Price"))
        sma20 = _number(row.get("_SMA20"))
        change = _number(row.get("Change %"))
        extension = ((price / sma20) - 1.0) * 100 if price > 0 and sma20 > 0 else 0.0
        relative_strength = change - universe_median_change

        trend_points = 20 if trend else 0
        breakout_points = 20 if breakout else 0
        liquidity_points = min(15.0, max(0.0, volume / 2.0 * 15.0))
        momentum_points = 10 if 50 <= rsi <= 65 else 6 if 45 <= rsi < 50 or 65 < rsi <= 70 else 0
        risk_points = min(10.0, max(0.0, rr / 2.0 * 10.0))
        extension_points = 10 if -1 <= extension <= 3 else 6 if -3 <= extension <= 5 else 0
        relative_points = 15 if relative_strength >= 2 else 12 if relative_strength > 0 else 7 if relative_strength >= -2 else 0

        score = round(trend_points + breakout_points + liquidity_points
                      + momentum_points + risk_points + extension_points
                      + relative_points)
        stars = 5 if score >= 85 else 4 if score >= 70 else 3 if score >= 55 else 2 if score >= 40 else 1

        if breakout and trend:
            entry_method = "Breakout confirmation; verify live retest/volume"
        elif trend and price > sma20 > 0:
            entry_method = "Pullback watch; wait for price confirmation"
        else:
            entry_method = "No confirmed entry method"

        flags = []
        if regime == "Negative breadth" and trend:
            flags.append("Positive stock trend conflicts with negative market breadth")
        if volume < 1.0:
            flags.append("Volume below 20-session average")
        if rsi > 70:
            flags.append("Momentum overbought")
        if extension > 5:
            flags.append("Price extended above SMA20")
        if rr < 1.5:
            flags.append("Risk/reward below 1.5R")
        if not breakout:
            flags.append("No confirmed 20-session closing breakout")

        row.update({
            "Research score": score,
            "Research stars": stars,
            "Market regime": regime,
            "Relative strength vs universe": round(relative_strength, 2),
            "Entry research": entry_method,
            "Research flags": "; ".join(flags) or "No major EOD research flags",
            "Research basis": "Daily official NSE/BSE OHLCV; ranking score, not win probability",
            "Research limitations": "Live session behaviour and benchmark/sector correlations are not present in this EOD snapshot",
        })
    return rows
