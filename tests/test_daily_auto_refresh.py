import hashlib

import pandas as pd

import scanner_engine


def _history(session_date):
    return {
        f"{exchange}:ABC": pd.DataFrame({
            "Date": [session_date],
            "Open": [10.0], "High": [11.0], "Low": [9.0],
            "Close": [10.5], "Volume": [1000],
        })
        for exchange in ("NSE", "BSE")
    }


def _prior_state(universe, session_date):
    keys = [f"{row.exchange}:{row.symbol}" for row in universe.itertuples()]
    fingerprint = hashlib.sha256(
        (scanner_engine.DATA_SOURCE_ID + "\n" + "\n".join(keys)).encode()
    ).hexdigest()
    records = {
        key: {
            "symbol": key.split(":", 1)[1],
            "exchange": key.split(":", 1)[0],
            "status": "analyzed",
            "candidate": True,
            "result": {"symbol": key.split(":", 1)[1], "exchange": key.split(":", 1)[0],
                       "score": 80, "volume_ratio": 1.5, "data_date": session_date},
        }
        for key in keys
    }
    return {
        "records": records,
        "universe_total": len(records),
        "universe_fingerprint": fingerprint,
        "data_source": scanner_engine.DATA_SOURCE_ID,
        "scan_date": session_date,
        "market_data_date": session_date,
        "updated": session_date,
    }


def test_same_official_session_reuses_saved_results(monkeypatch, tmp_path):
    universe = pd.DataFrame([
        {"symbol": "ABC", "exchange": "NSE"},
        {"symbol": "ABC", "exchange": "BSE"},
    ])
    state = _prior_state(universe, "2026-12-04")
    monkeypatch.setattr(scanner_engine, "load_progress", lambda include_legacy=False: state)
    monkeypatch.setattr(scanner_engine, "STATE_FILE", str(tmp_path / "scanner_progress.json"))
    monkeypatch.setattr(scanner_engine, "REMOTE_CLEAR_MARKER", str(tmp_path / "remote-cleared"))
    monkeypatch.setattr(
        scanner_engine, "_scan_one_status",
        lambda row, history: (_ for _ in ()).throw(AssertionError("same-session results rescanned")),
    )

    _, summary, _ = scanner_engine.scan_batch(
        universe, batch_size=10, workers=1, market_history=_history("2026-12-04")
    )

    assert summary["processed"] == 2
    assert summary["pending"] == 0
    assert summary["analyzed"] == 2


def test_new_official_session_rescans_all_stocks(monkeypatch, tmp_path):
    universe = pd.DataFrame([
        {"symbol": "ABC", "exchange": "NSE"},
        {"symbol": "ABC", "exchange": "BSE"},
    ])
    state = _prior_state(universe, "2026-12-04")
    scanned = []
    monkeypatch.setattr(scanner_engine, "load_progress", lambda include_legacy=False: state)
    monkeypatch.setattr(scanner_engine, "STATE_FILE", str(tmp_path / "scanner_progress.json"))
    monkeypatch.setattr(scanner_engine, "REMOTE_CLEAR_MARKER", str(tmp_path / "remote-cleared"))

    def fake_scan(row, history):
        scanned.append((row["exchange"], row["symbol"]))
        return {
            "status": "analyzed",
            "candidate": True,
            "result": {
                "symbol": row["symbol"], "exchange": row["exchange"],
                "score": 80, "volume_ratio": 1.5,
            },
        }

    monkeypatch.setattr(scanner_engine, "_scan_one_status", fake_scan)
    _, summary, _ = scanner_engine.scan_batch(
        universe, batch_size=10, workers=1, market_history=_history("2026-12-07")
    )

    assert len(scanned) == 2
    assert summary["analyzed"] == 2
    assert summary["pending"] == 0
    checkpoint = (tmp_path / "scanner_progress.json").read_text()
    assert '"market_data_date": "2026-12-07"' in checkpoint
    saved = __import__("json").loads(checkpoint)
    assert saved["previous_session"]["scan_date"] == "2026-12-04"
    assert len(saved["previous_session"]["candidates"]) == 2
    assert {row["exchange"] for row in saved["previous_session"]["candidates"]} == {"NSE", "BSE"}


def test_same_session_rescans_records_whose_saved_data_date_is_stale(monkeypatch, tmp_path):
    universe = pd.DataFrame([
        {"symbol": "ABC", "exchange": "NSE"},
        {"symbol": "ABC", "exchange": "BSE"},
    ])
    state = _prior_state(universe, "2026-12-11")
    for record in state["records"].values():
        record["result"]["data_date"] = "1796342400000000"  # 2026-12-04, legacy epoch-us format

    scanned = []
    monkeypatch.setattr(scanner_engine, "load_progress", lambda include_legacy=False: state)
    monkeypatch.setattr(scanner_engine, "STATE_FILE", str(tmp_path / "scanner_progress.json"))
    monkeypatch.setattr(scanner_engine, "REMOTE_CLEAR_MARKER", str(tmp_path / "remote-cleared"))

    def fake_scan(row, history):
        scanned.append((row["exchange"], row["symbol"]))
        return {
            "status": "analyzed",
            "candidate": True,
            "result": {
                "symbol": row["symbol"], "exchange": row["exchange"],
                "score": 90, "volume_ratio": 2.0, "data_date": "2026-12-11",
            },
        }

    monkeypatch.setattr(scanner_engine, "_scan_one_status", fake_scan)
    _, summary, _ = scanner_engine.scan_batch(
        universe, batch_size=10, workers=1, market_history=_history("2026-12-11")
    )

    assert len(scanned) == 2
    assert summary["analyzed"] == 2
    assert summary["pending"] == 0
    assert scanner_engine._saved_data_date("1796342400000000").isoformat() == "2026-12-04"



def test_old_last_trade_is_not_a_current_session_candidate(monkeypatch, tmp_path):
    universe = pd.DataFrame([
        {"symbol": "ABC", "exchange": "NSE"},
        {"symbol": "ABC", "exchange": "BSE"},
    ])
    state = _prior_state(universe, "2026-12-11")
    for record in state["records"].values():
        record["result"]["data_date"] = "2026-12-04"

    market_history = {
        "NSE:ABC": pd.DataFrame({
            "Date": ["2026-12-04"], "Open": [10.0], "High": [11.0],
            "Low": [9.0], "Close": [10.5], "Volume": [1000],
        }),
        "BSE:ABC": pd.DataFrame({
            "Date": ["2026-12-11"], "Open": [10.0], "High": [11.0],
            "Low": [9.0], "Close": [10.5], "Volume": [1000],
        }),
        # Establish the latest NSE session even though ABC did not trade then.
        "NSE:XYZ": pd.DataFrame({
            "Date": ["2026-12-11"], "Open": [20.0], "High": [21.0],
            "Low": [19.0], "Close": [20.5], "Volume": [2000],
        }),
    }
    scanned = []

    monkeypatch.setattr(scanner_engine, "load_progress", lambda include_legacy=False: state)
    monkeypatch.setattr(scanner_engine, "STATE_FILE", str(tmp_path / "scanner_progress.json"))
    monkeypatch.setattr(scanner_engine, "REMOTE_CLEAR_MARKER", str(tmp_path / "remote-cleared"))

    def fake_scan(row, history):
        scanned.append(row["exchange"])
        data_date = "2026-12-04" if row["exchange"] == "NSE" else "2026-12-11"
        return {
            "status": "analyzed",
            "candidate": True,
            "result": {
                "symbol": row["symbol"], "exchange": row["exchange"],
                "score": 95, "volume_ratio": 2.0, "data_date": data_date,
                "price": 10.5, "entry": 10.5, "stop_loss": 9.5,
                "target1": 11.5, "target2": 12.5, "target3": 13.5,
            },
        }

    monkeypatch.setattr(scanner_engine, "_scan_one_status", fake_scan)
    candidates, summary, _ = scanner_engine.scan_batch(
        universe, batch_size=10, workers=1, market_history=market_history
    )

    assert set(scanned) == {"NSE", "BSE"}
    assert summary["candidates"] == 1
    assert len(candidates) == 1
    assert candidates.iloc[0]["exchange"] == "BSE"
    saved = __import__("json").loads((tmp_path / "scanner_progress.json").read_text())
    assert saved["records"]["NSE:ABC"]["candidate"] is False
    assert saved["records"]["NSE:ABC"]["result"]["freshness_status"] == "stale"
    assert saved["records"]["BSE:ABC"]["result"]["freshness_status"] == "current"


def test_compact_snapshot_excludes_stale_and_non_candidate_rows():
    from scripts.background_scan import _fresh_nse_snapshot_rows

    state = {
        "scan_date": "2026-12-11",
        "records": {
            "NSE:FRESH": {
                "status": "analyzed", "exchange": "NSE", "candidate": True,
                "result": {"data_date": "2026-12-11", "score": 80, "volume_ratio": 2},
            },
            "NSE:OLD": {
                "status": "analyzed", "exchange": "NSE", "candidate": True,
                "result": {"data_date": "1796342400000000", "score": 100, "volume_ratio": 5},
            },
            "NSE:NOTCANDIDATE": {
                "status": "analyzed", "exchange": "NSE", "candidate": False,
                "result": {"data_date": "2026-12-11", "score": 99, "volume_ratio": 4},
            },
            "BSE:OTHER": {
                "status": "analyzed", "exchange": "BSE", "candidate": True,
                "result": {"data_date": "2026-12-11", "score": 95, "volume_ratio": 3},
            },
        },
    }

    rows = _fresh_nse_snapshot_rows(state)

    assert len(rows) == 1
    assert rows[0]["result"]["data_date"] == "2026-12-11"



def test_company_name_map_includes_nse_security_master(monkeypatch):
    import trade_plan_helpers as helpers

    nse = pd.DataFrame([{
        "symbol": "KSHINTL", "name": "KSH International Ltd",
        "isin": "INE0XYZ01010", "exchange": "NSE", "series": "EQ",
    }])
    bse = pd.DataFrame([{
        "symbol": "544275", "name": "ICICI Prudential Nifty200 Value 30 ETF",
        "isin": "INF109KC1VY1", "exchange": "BSE", "series": "A",
    }])
    monkeypatch.setattr(helpers, "fetch_nse_universe", lambda: nse)
    monkeypatch.setattr(helpers, "fetch_bse_universe", lambda: bse)
    monkeypatch.setattr(helpers, "_fetch_bse_fyers_master", lambda: pd.DataFrame())
    helpers._company_name_map.clear()

    names = helpers._company_name_map()
    assert names[("NSE", "KSHINTL")] == "KSH International Ltd"
    assert names[("BSE", "544275")] == "ICICI Prudential Nifty200 Value 30 ETF"
    helpers._company_name_map.clear()



def test_dashboard_does_not_fall_back_to_stale_local_snapshot(monkeypatch):
    import app
    import snapshot_adapter

    stale_local = {
        "scan_date": "2026-12-04",
        "source": "NSE+BSE official UDiFF bhavcopy",
        "data_type": "official_eod",
        "last_updated": "2026-12-04T18:00:00",
        "intraday": [{"Symbol": "KSHINTL", "Score": 100}],
    }
    monkeypatch.setattr(snapshot_adapter, "load_official_snapshot", lambda: None)
    monkeypatch.setattr(app, "_read", lambda name, default=None: stale_local)
    assert app.load_snapshot() is None
