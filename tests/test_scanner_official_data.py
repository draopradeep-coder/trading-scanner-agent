import numpy as np
import pandas as pd

from scanner_engine import DATA_SOURCE_ID, _scan_one_status


def test_scanner_calculates_from_supplied_official_exchange_history():
    dates = pd.bdate_range("2026-09-01", periods=65)
    close = pd.Series(np.linspace(100, 125, len(dates)))
    history = pd.DataFrame({
        "Date": dates,
        "Open": close - 0.5,
        "High": close + 1.0,
        "Low": close - 1.0,
        "Close": close,
        "Volume": 100000,
    })
    outcome = _scan_one_status(
        {"symbol": "RELIANCE", "exchange": "NSE"},
        {"NSE:RELIANCE": history},
    )
    assert outcome["status"] == "analyzed"
    assert outcome["result"]["data_source"] == DATA_SOURCE_ID
    assert outcome["result"]["price"] == round(float(close.iloc[-1]), 2)


def test_scanner_does_not_substitute_another_price_provider_for_missing_official_rows():
    outcome = _scan_one_status(
        {"symbol": "UNKNOWN", "exchange": "BSE"},
        {},
    )
    assert outcome["status"] == "failed"
    assert "official NSE/BSE UDiFF" in outcome["reason"]


def test_scanner_accepts_exactly_50_official_sessions_and_formats_date():
    dates = pd.bdate_range("2026-10-01", periods=50)
    close = pd.Series(np.linspace(100, 110, len(dates)))
    history = pd.DataFrame({
        "Date": dates,
        "Open": close - 0.5,
        "High": close + 1.0,
        "Low": close - 1.0,
        "Close": close,
        "Volume": 100000,
    })
    outcome = _scan_one_status(
        {"symbol": "TEST50", "exchange": "NSE"},
        {"NSE:TEST50": history},
    )
    assert outcome["status"] == "analyzed"
    assert outcome["result"]["data_date"] == dates[-1].strftime("%Y-%m-%d")
