import pytest
import snapshot_adapter
from snapshot_adapter import build_app_snapshot


@pytest.fixture(autouse=True)
def prevent_network_name_lookup(monkeypatch):
    monkeypatch.setattr(snapshot_adapter, "_load_company_name_lookup", lambda: {})

def _checkpoint():
    return {
        "data_source": "NSE+BSE official UDiFF bhavcopy",
        "scan_date": "2026-12-04", "updated": "2026-12-04T17:39:15+05:30",
        "scan_started_at": "2026-12-04T09:00:00+05:30", "universe_total": 3,
        "records": {
            "NSE:AAA": {"status": "analyzed", "result": {
                "symbol": "AAA", "exchange": "NSE", "company_name": "Alpha Limited", "price": 100, "previous_close": 98, "change_pct": 2.04, "entry": 100,
                "stop_loss": 95, "target1": 105, "target2": 110, "target3": 115,
                "score": 86, "rsi14": 60, "atr14": 3, "volume_ratio": 1.8,
                "breakout20": True, "trend_up": True, "data_date": "2026-12-04",
                "quality_warnings": []}},
            "BSE:BBB": {"status": "failed", "symbol": "BBB", "exchange": "BSE", "company_name": "Beta Industries", "reason": "No history"},
            "NSE:CCC": {"status": "analyzed", "result": {
                "symbol": "CCC", "exchange": "NSE", "company_name": "Charlie Limited", "price": 50, "previous_close": 51, "change_pct": -1.96, "entry": 50,
                "stop_loss": 47, "target1": 53, "target2": 56, "target3": 59,
                "score": 58, "rsi14": 55, "atr14": 2, "volume_ratio": 1.0,
                "breakout20": False, "trend_up": True, "data_date": "2026-12-04",
                "quality_warnings": ["No breakout"]}},
        },
    }

def test_adapter_maps_full_coverage_and_failures_without_hiding_valid_rows():
    snap = build_app_snapshot(_checkpoint())
    assert snap["scan_status"] == "complete"
    assert snap["coverage"] == {"Universe": 3, "NSE stocks": 2, "BSE stocks": 1,
                                "Analysed": 2, "Failed": 1, "Pending": 0}
    assert [r["Symbol"] for r in snap["recommendations"]] == ["AAA", "CCC"]
    assert [r["Company"] for r in snap["recommendations"]] == ["Alpha Limited", "Charlie Limited"]
    assert snap["universe"][1]["Company"] == "Beta Industries"
    assert snap["failures"][0]["Company"] == "Beta Industries"
    assert snap["failures"][0]["Reason"] == "No history"
    assert snap["breadth"]["Advancing"] == 1
    assert snap["breadth"]["Declining"] == 1
    assert snap["breadth"]["Unchanged"] == 0
    assert snap["breadth"]["Stocks with change data"] == 2
    assert snap["recommendations"][0]["Previous close"] == 98

def test_adapter_never_labels_eod_as_live():
    assert build_app_snapshot(_checkpoint())["data_type"] == "official_eod"


def test_trade_plans_use_strict_quality_filters_and_limit_ten():
    data = _checkpoint()
    for i in range(12):
        data["records"][f"NSE:GOOD{i:02d}"] = {
            "status": "analyzed",
            "result": {
                "symbol": f"GOOD{i:02d}", "exchange": "NSE",
                "company_name": f"Good Company {i}", "price": 100,
                "previous_close": 99, "change_pct": 1.01, "entry": 100,
                "stop_loss": 95, "target1": 105, "target2": 110,
                "target3": 115, "score": 86, "rsi14": 60,
                "atr14": 3, "volume_ratio": 1.8, "breakout20": True,
                "trend_up": True, "data_date": "2026-12-04",
                "quality_warnings": [],
            },
        }
    snap = build_app_snapshot(data)
    assert len(snap["intraday"]) == 10
    assert len(snap["swing"]) == 10
    assert all(row["Score"] >= 70 for row in snap["intraday"] + snap["swing"])
    assert all(row["Breakout"] and row["Volume ratio"] >= 1.5
               for row in snap["intraday"])
    assert all(row["Trend"] == "UP" for row in snap["swing"])
    assert "CCC" not in [row["Symbol"] for row in snap["intraday"] + snap["swing"]]


def test_adapter_marks_new_and_retained_candidates_against_prior_session():
    data = _checkpoint()
    data["previous_session"] = {
        "scan_date": "2026-12-03",
        "candidates": [
            {"exchange": "NSE", "symbol": "AAA", "score": 80},
            {"exchange": "NSE", "symbol": "OLD", "score": 75},
        ],
    }
    snap = build_app_snapshot(data)
    by_symbol = {row["Symbol"]: row for row in snap["recommendations"]}
    assert by_symbol["AAA"]["Selection"] == "RETAINED"
    assert by_symbol["AAA"]["Score change"] == 6
    assert by_symbol["CCC"]["Selection"] == "NEW"
    assert by_symbol["CCC"]["Score change"] is None
    assert snap["previous_session"]["scan_date"] == "2026-12-03"
    assert snap["previous_session"]["candidate_count"] == 2

def test_adapter_rejects_unverified_sources():
    data = _checkpoint()
    data["data_source"] = "Yahoo Finance"
    assert build_app_snapshot(data) is None

def test_adapter_reports_pending_symbols():
    data = _checkpoint()
    data["universe_total"] = 4
    snap = build_app_snapshot(data)
    assert snap["scan_status"] == "partial"
    assert snap["coverage"]["Pending"] == 1



def test_snapshot_resolves_legacy_bse_numeric_scrip_code(monkeypatch):
    data = _checkpoint()
    data["universe_total"] = 4
    data["records"]["BSE:544275"] = {
        "status": "analyzed",
        "symbol": "544275",
        "exchange": "BSE",
        "company_name": "544275",
        "result": {
            "symbol": "544275", "exchange": "BSE", "company_name": "544275",
            "price": 15.5, "previous_close": 15.2, "change_pct": 1.97,
            "entry": 15.5, "stop_loss": 15.0, "target1": 16.0,
            "target2": 16.5, "target3": 17.0, "score": 70,
            "rsi14": 60, "atr14": 0.3, "volume_ratio": 1.4,
            "breakout20": True, "trend_up": True, "data_date": "2026-12-04",
            "quality_warnings": [],
        },
    }
    monkeypatch.setattr(
        snapshot_adapter, "_load_company_name_lookup",
        lambda: {("BSE", "544275"): "ICICI Prudential Nifty200 Value 30 ETF"},
    )

    snap = build_app_snapshot(data)
    row = next(item for item in snap["recommendations"] if item["Symbol"] == "544275")
    assert row["Company"] == "ICICI Prudential Nifty200 Value 30 ETF"
    universe_row = next(item for item in snap["universe"] if item["Symbol"] == "544275")
    assert universe_row["Company"] == "ICICI Prudential Nifty200 Value 30 ETF"



def test_snapshot_excludes_old_per_stock_rows_from_recommendations():
    data = _checkpoint()
    data["records"]["NSE:STALE"] = {
        "status": "analyzed",
        "symbol": "STALE",
        "exchange": "NSE",
        "company_name": "Stale Example Ltd",
        "result": {
            "symbol": "STALE", "exchange": "NSE", "company_name": "Stale Example Ltd",
            "price": 999, "entry": 999, "stop_loss": 900,
            "target1": 1100, "target2": 1200, "target3": 1300,
            "score": 100, "rsi14": 50, "atr14": 5, "volume_ratio": 9,
            "breakout20": True, "trend_up": True, "data_date": "2026-12-03",
            "quality_warnings": [],
        },
    }
    data["universe_total"] = 4
    snap = build_app_snapshot(data)
    assert "STALE" in [row["Symbol"] for row in snap["universe"]]
    assert "STALE" not in [row["Symbol"] for row in snap["recommendations"]]
    assert "STALE" not in [row["Symbol"] for row in snap["intraday"]]
    assert "STALE" not in [row["Symbol"] for row in snap["swing"]]



def test_ranking_prefers_new_setup_over_unchanged_equal_score_repeat():
    data = _checkpoint()
    new_result = dict(data["records"]["NSE:AAA"]["result"])
    new_result["symbol"] = "NEW"
    new_result["company_name"] = "New Company Limited"
    data["records"]["NSE:NEW"] = {"status": "analyzed", "result": new_result}
    data["universe_total"] = 4
    data["previous_session"] = {
        "scan_date": "2026-12-03",
        "candidates": [{"exchange": "NSE", "symbol": "AAA", "score": 86}],
    }
    snap = build_app_snapshot(data)
    assert snap["recommendations"][0]["Symbol"] == "NEW"
    assert next(r for r in snap["recommendations"] if r["Symbol"] == "AAA")["Selection"] == "RETAINED"
