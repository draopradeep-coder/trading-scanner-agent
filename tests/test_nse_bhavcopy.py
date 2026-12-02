from datetime import date

import pandas as pd
import pytest

from nse_bhavcopy import NSEDataError, archive_url, normalize_bhavcopy


def test_archive_url_uses_udiff_daily_filename():
    assert archive_url(date(2026, 12, 2)).endswith(
        "BhavCopy_NSE_CM_0_0_0_20261202_F_0000.csv.zip"
    )


def test_normalize_bhavcopy_maps_ohlcv_and_keeps_series():
    raw = pd.DataFrame([{
        "TradDt": "2026-12-02",
        "TckrSymb": "RELIANCE",
        "SctySrs": "EQ",
        "OpnPric": "1500.0",
        "HghPric": "1520.0",
        "LwPric": "1490.0",
        "ClsPric": "1510.0",
        "TtlTradgVol": "123456",
        "ISIN": "INE002A01018",
    }])
    result = normalize_bhavcopy(raw)
    assert len(result) == 1
    row = result.iloc[0]
    assert row["Symbol"] == "RELIANCE"
    assert row["Series"] == "EQ"
    assert row["Close"] == 1510.0
    assert row["Volume"] == 123456
    assert row["ISIN"] == "INE002A01018"


def test_normalize_rejects_unexpected_archive_schema():
    with pytest.raises(NSEDataError, match="missing columns"):
        normalize_bhavcopy(pd.DataFrame([{"symbol": "RELIANCE"}]))
