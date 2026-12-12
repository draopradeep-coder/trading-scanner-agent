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
