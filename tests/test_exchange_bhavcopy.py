from datetime import date

import pandas as pd
import pytest

from exchange_bhavcopy import (
    ExchangeDataError,
    bse_archive_url,
    nse_archive_url,
    normalize_exchange_bhavcopy,
    _validate_archive_coverage,
)


def test_official_archive_urls_use_exchange_udiff_names():
    day = date(2026, 12, 3)
    assert nse_archive_url(day).endswith("BhavCopy_NSE_CM_0_0_0_20261203_F_0000.csv.zip")
    assert bse_archive_url(day).endswith("BhavCopy_BSE_CM_0_0_0_20261203_F_0000.CSV")


def test_nse_udiff_rows_normalize_to_symbol_ohlcv():
    raw = pd.DataFrame([{
        "TradDt": "2026-12-03",
        "TckrSymb": "RELIANCE",
        "SctySrs": "EQ",
        "OpnPric": "1500",
        "HghPric": "1520",
        "LwPric": "1490",
        "ClsPric": "1510",
        "TtlTradgVol": "123456",
    }])
    result = normalize_exchange_bhavcopy(raw, "NSE", date(2026, 12, 3))
    assert len(result) == 1
    assert result.iloc[0]["Symbol"] == "RELIANCE"
    assert result.iloc[0]["Close"] == 1510
    assert result.iloc[0]["Volume"] == 123456


def test_bse_udiff_uses_financial_instrument_id_for_scrip_code():
    raw = pd.DataFrame([{
        "TradDt": "2026-12-03",
        "FinInstrmId": 500325.0,
        "TckrSymb": "RELIANCE",
        "SctySrs": "A",
        "OpnPric": "1500",
        "HghPric": "1520",
        "LwPric": "1490",
        "ClsPric": "1510",
        "TtlTradgVol": "123456",
    }])
    result = normalize_exchange_bhavcopy(raw, "BSE", date(2026, 12, 3))
    assert len(result) == 1
    assert result.iloc[0]["Symbol"] == "500325"


def test_normalizer_rejects_unrecognized_official_schema():
    with pytest.raises(ExchangeDataError, match="missing required fields"):
        normalize_exchange_bhavcopy(pd.DataFrame([{"symbol": "X"}]), "NSE", date(2026, 12, 3))



def test_normalizer_rejects_archive_payload_for_wrong_trade_date():
    raw = pd.DataFrame([{
        "TradDt": "2026-12-04",
        "TckrSymb": "RELIANCE",
        "SctySrs": "EQ",
        "OpnPric": "1500",
        "HghPric": "1520",
        "LwPric": "1490",
        "ClsPric": "1510",
        "TtlTradgVol": "123456",
    }])
    with pytest.raises(ExchangeDataError, match="archive date mismatch"):
        normalize_exchange_bhavcopy(raw, "NSE", date(2026, 12, 11))


def test_archive_coverage_rejects_tiny_payload_even_when_date_matches():
    one_row = pd.DataFrame([{"Symbol": "RELIANCE"}])
    with pytest.raises(ExchangeDataError, match="archive coverage too small"):
        _validate_archive_coverage(one_row, "NSE", date(2026, 12, 11))


def test_archive_coverage_accepts_expected_exchange_sized_payload(monkeypatch):
    import exchange_bhavcopy

    monkeypatch.setitem(exchange_bhavcopy.MIN_ARCHIVE_ROWS, "NSE", 2)
    two_rows = pd.DataFrame([{"Symbol": "A"}, {"Symbol": "B"}])
    assert len(_validate_archive_coverage(two_rows, "NSE", date(2026, 12, 11))) == 2
