from datetime import date

from trade_plan_helpers import _is_latest_completed_session


def test_friday_scan_is_valid_on_saturday():
    assert _is_latest_completed_session("2026-12-04", date(2026, 12, 5))


def test_friday_scan_is_valid_on_sunday():
    assert _is_latest_completed_session("2026-12-04", date(2026, 12, 6))


def test_friday_scan_is_valid_on_monday_pre_market():
    assert _is_latest_completed_session("2026-12-04", date(2026, 12, 7))


def test_previous_session_is_valid_on_tuesday():
    assert _is_latest_completed_session("2026-12-07", date(2026, 12, 8))


def test_two_sessions_old_data_is_rejected_on_weekday():
    assert not _is_latest_completed_session("2026-12-04", date(2026, 12, 8))


def test_future_scan_date_is_rejected():
    assert not _is_latest_completed_session("2026-12-08", date(2026, 12, 7))



def test_bse_numeric_scrip_code_resolves_to_company_name(monkeypatch):
    import pandas as pd
    import trade_plan_helpers

    monkeypatch.setattr(
        trade_plan_helpers,
        "_company_name_map",
        lambda: {("BSE", "544275"): "Example Industries Limited"},
    )
    result = trade_plan_helpers._attach_company_names(
        pd.DataFrame([{"symbol": 544275.0, "exchange": "BSE"}])
    )
    assert result.loc[0, "company_name"] == "Example Industries Limited"


def test_unresolved_bse_code_is_labelled_not_misrepresented_as_company_name(monkeypatch):
    import pandas as pd
    import trade_plan_helpers

    monkeypatch.setattr(trade_plan_helpers, "_company_name_map", lambda: {})
    result = trade_plan_helpers._attach_company_names(
        pd.DataFrame([{"symbol": "544275", "exchange": "BSE"}])
    )
    assert result.loc[0, "company_name"] == "Name unavailable (544275)"



def test_bse_name_map_does_not_depend_on_combined_nse_universe(monkeypatch):
    import pandas as pd
    import trade_plan_helpers

    monkeypatch.setattr(
        trade_plan_helpers,
        "fetch_bse_universe",
        lambda: pd.DataFrame([
            {"exchange": "BSE", "symbol": "544275", "name": "Issuer Example Limited"},
            {"exchange": "BSE", "symbol": "544664", "name": "544664"},
        ]),
    )
    monkeypatch.setattr(
        trade_plan_helpers,
        "_fetch_bse_fyers_master",
        lambda: pd.DataFrame([
            {"exchange": "BSE", "symbol": "544664", "name": "Second Example Limited"},
        ]),
    )
    names = trade_plan_helpers._company_name_map()
    assert names[("BSE", "544275")] == "Issuer Example Limited"
    assert names[("BSE", "544664")] == "Second Example Limited"



def test_bse_code_uses_isin_to_join_ticker_keyed_fyers_name(monkeypatch):
    import pandas as pd
    import universe

    bse = pd.DataFrame([
        {"exchange": "BSE", "symbol": "544275", "name": "VAL30IETF", "isin": "INF109KC16X5"},
        {"exchange": "BSE", "symbol": "544664", "name": "544664", "isin": "INE0XYZ01011"},
        {"exchange": "BSE", "symbol": "500325", "name": "Reliance Industries Limited", "isin": "INE002A01018"},
    ])
    fyers = pd.DataFrame([
        {"exchange": "BSE", "symbol": "VAL30IETF", "name": "ICICI Prudential Nifty200 Value 30 ETF", "isin": "INF109KC16X5"},
        {"exchange": "BSE", "symbol": "SAMPLE", "name": "Second Example Limited", "isin": "INE0XYZ01011"},
        {"exchange": "BSE", "symbol": "OTHERETF", "name": "Generic Asset Management Company", "isin": "INF000000001"},
    ])

    enriched = universe._enrich_bse_names_with_fyers(bse, fyers)
    by_code = enriched.set_index("symbol")["name"].to_dict()
    assert by_code["544275"] == "ICICI Prudential Nifty200 Value 30 ETF"
    assert by_code["544664"] == "Second Example Limited"
    assert by_code["500325"] == "Reliance Industries Limited"


def test_bse_scrip_name_parser_recognises_common_company_name_fields():
    from universe import _parse_bse_api_payload

    parsed = _parse_bse_api_payload([
        {"SCRIP_CD": "544275", "SCRIP_NAME": "ICICI Prudential Nifty200 Value 30 ETF", "ISIN_NUMBER": "INF109KC16X5"},
        {"SCRIP_CD": "544664", "ISSUER_NAME": "Second Example Limited", "ISIN_NUMBER": "INE0XYZ01011"},
    ])
    by_code = parsed.set_index("symbol")["name"].to_dict()
    assert by_code["544275"] == "ICICI Prudential Nifty200 Value 30 ETF"
    assert by_code["544664"] == "Second Example Limited"



def test_bse_security_name_takes_priority_over_issuer_name():
    from universe import _parse_bse_api_payload

    parsed = _parse_bse_api_payload([{
        "SCRIP_CD": "544275",
        "SCRIP_NAME": "ICICI Prudential Nifty200 Value 30 ETF",
        "ISSUER_NAME": "ICICI Prudential Mutual Fund",
        "ISIN_NUMBER": "INF109KC16X5",
    }])
    assert parsed.loc[0, "name"] == "ICICI Prudential Nifty200 Value 30 ETF"



def test_bse_security_name_is_not_replaced_by_generic_fund_house():
    import pandas as pd
    import universe

    bse = pd.DataFrame([{
        "exchange": "BSE", "symbol": "544276",
        "name": "ICICI Prudential Nifty200 Quality 30 ETF",
        "isin": "INF000000001",
    }])
    fyers = pd.DataFrame([{
        "exchange": "BSE", "symbol": "OTHERETF",
        "name": "Generic Asset Management Company",
        "isin": "INF000000001",
    }])
    enriched = universe._enrich_bse_names_with_fyers(bse, fyers)
    assert enriched.loc[0, "name"] == "ICICI Prudential Nifty200 Quality 30 ETF"



def test_legacy_epoch_microsecond_data_date_is_parsed():
    from trade_plan_helpers import _as_date

    assert _as_date("1796342400000000") == date(2026, 12, 4)


def test_iso_timestamp_data_date_is_parsed():
    from trade_plan_helpers import _as_date

    assert _as_date("2026-12-11T00:00:00") == date(2026, 12, 11)
