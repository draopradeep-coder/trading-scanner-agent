import pytest

from public_intraday_feed import yahoo_ticker


def test_nse_symbol_gets_one_suffix():
    assert yahoo_ticker("RELIANCE", "NSE") == "RELIANCE.NS"


def test_existing_suffix_is_not_duplicated():
    assert yahoo_ticker("AXISBANK.NS", "NSE") == "AXISBANK.NS"


def test_bse_suffix_is_normalized():
    assert yahoo_ticker("500325", "BSE") == "500325.BO"


@pytest.mark.parametrize("symbol", ["", "RELIANCE NSE", "ABC/DEF"])
def test_invalid_symbol_is_rejected(symbol):
    with pytest.raises(ValueError):
        yahoo_ticker(symbol, "NSE")
