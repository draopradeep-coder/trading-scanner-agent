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
