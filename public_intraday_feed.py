"""Free public intraday candle adapter for Indian cash equities.

Yahoo Finance's public chart endpoint is unofficial and may be delayed, rate-limited,
or unavailable. Never describe these quotes as exchange-direct or guaranteed real-time.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

import pandas as pd

IST = "Asia/Kolkata"
YAHOO_CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{ticker}"


def yahoo_ticker(symbol: str, exchange: str = "NSE") -> str:
    """Normalize an NSE/BSE cash symbol without duplicating exchange suffixes."""
    value = str(symbol or "").strip().upper()
    for suffix in (".NS", ".BO"):
        if value.endswith(suffix):
            value = value[:-len(suffix)]
    if not value or any(ch in value for ch in "/\\ "):
        raise ValueError("Invalid cash-equity symbol.")
    suffix = ".BO" if str(exchange).upper() == "BSE" else ".NS"
    return value + suffix


def fetch_intraday_bars(symbol: str, exchange: str = "NSE", timeout: int = 10):
    """Fetch 1-minute public candles and return (IST-indexed DataFrame, metadata)."""
    ticker = yahoo_ticker(symbol, exchange)
    query = urllib.parse.urlencode({
        "range": "1d",
        "interval": "1m",
        "includePrePost": "false",
        "events": "div,splits",
    })
    url = YAHOO_CHART_URL.format(ticker=urllib.parse.quote(ticker, safe="")) + "?" + query
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; TraderPrpResearch/1.0)",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise RuntimeError(f"Public intraday feed unavailable for {ticker}: {exc}") from exc

    chart = payload.get("chart", {})
    if chart.get("error"):
        raise RuntimeError(f"{ticker}: {chart['error'].get('description', 'quote provider error')}")
    results = chart.get("result") or []
    if not results:
        raise RuntimeError(f"No intraday candles returned for {ticker}.")
    result = results[0]
    timestamps = result.get("timestamp") or []
    quote_blocks = (result.get("indicators") or {}).get("quote") or []
    if not timestamps or not quote_blocks:
        raise RuntimeError(f"No usable intraday OHLCV candles returned for {ticker}.")
    quote = quote_blocks[0]
    frame = pd.DataFrame({
        "Open": quote.get("open", []),
        "High": quote.get("high", []),
        "Low": quote.get("low", []),
        "Close": quote.get("close", []),
        "Volume": quote.get("volume", []),
    }, index=pd.to_datetime(timestamps, unit="s", utc=True).tz_convert(IST))
    frame.index.name = "Datetime"
    frame = frame.apply(pd.to_numeric, errors="coerce").dropna(subset=["Open", "High", "Low", "Close", "Volume"])
    frame = frame[~frame.index.duplicated(keep="last")].sort_index()
    if frame.empty:
        raise RuntimeError(f"Provider returned no complete OHLCV rows for {ticker}.")

    meta = result.get("meta") or {}
    return frame, {
        "ticker": ticker,
        "provider": "Yahoo Finance public chart endpoint",
        "currency": meta.get("currency"),
        "exchange": meta.get("fullExchangeName") or meta.get("exchangeName"),
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
        "last_bar_time": frame.index[-1].isoformat(),
        "last_bar_epoch": int(frame.index[-1].timestamp()),
        "provider_market_time": meta.get("regularMarketTime"),
        "provider_market_price": meta.get("regularMarketPrice"),
        "disclaimer": "Unofficial public feed; may be delayed and is not guaranteed real-time.",
    }
