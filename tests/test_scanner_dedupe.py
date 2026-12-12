import tempfile
from unittest.mock import patch
import pandas as pd
import scanner_engine as se


def _verified_market_history():
    frame = pd.DataFrame({
        "Date": ["2026-12-07"], "Open": [10.0], "High": [11.0],
        "Low": [9.0], "Close": [10.5], "Volume": [1000],
    })
    return {"NSE:REFERENCE": frame, "BSE:REFERENCE": frame}


def test_canonical_key_strips_exchange_suffix():
    assert se._canonical_key({"exchange": "nse", "symbol": "abc.NS"}) == "NSE:ABC"
    assert se._canonical_key({"exchange": "BSE", "symbol": "abc.BO"}) == "BSE:ABC"


def test_scan_batch_deduplicates_normalized_universe_and_counts_pending():
    universe = pd.DataFrame([
        {"exchange": "NSE", "symbol": "ABC"},
        {"exchange": "NSE", "symbol": "ABC.NS"},
        {"exchange": "BSE", "symbol": "XYZ.BO"},
    ])
    outcomes = []
    def fake_scan(row, market_history):
        outcomes.append(row["symbol"])
        return {"status": "analyzed", "result": {"symbol": row["symbol"], "score": 50, "volume_ratio": 1.0, "data_date": "2026-12-07"}, "candidate": True}

    with tempfile.TemporaryDirectory() as tmp:
        state_file = tmp + "/progress.json"
        with patch.object(se, "STATE_FILE", state_file), patch.object(se, "_load_remote_progress", return_value=None), patch.object(se, "_scan_one_status", fake_scan):
            candidates, summary, status = se.scan_batch(universe, batch_size=1000, workers=2, market_history=_verified_market_history())
            assert len(outcomes) == 2
            assert summary["requested"] == 2
            assert summary["analyzed"] == 2
            assert summary["pending"] == 0
            assert len(candidates) == 2
            assert len(status) == 2

def test_retry_failed_only_retries_failed_records():
    universe = pd.DataFrame([
        {"exchange": "NSE", "symbol": "ABC"},
        {"exchange": "NSE", "symbol": "DEF"},
    ])
    with tempfile.TemporaryDirectory() as tmp:
        state_file = tmp + "/progress.json"
        def fake_scan(row, market_history):
            return {"status": "failed", "reason": "temporary"}
        with patch.object(se, "STATE_FILE", state_file), patch.object(se, "_load_remote_progress", return_value=None), patch.object(se, "_scan_one_status", fake_scan):
            _, first, _ = se.scan_batch(universe, batch_size=1000, workers=1, market_history=_verified_market_history())
            assert first["failed"] == 2
            calls = []
            def retry_scan(row, market_history):
                calls.append(row["symbol"])
                return {"status": "analyzed", "result": {"symbol": row["symbol"], "score": 50, "volume_ratio": 1.0, "data_date": "2026-12-07"}, "candidate": True}
            with patch.object(se, "_scan_one_status", retry_scan):
                candidates, summary, status = se.scan_batch(universe, batch_size=1000, retry_failed=True, workers=1, market_history=_verified_market_history())
            assert set(calls) == {"ABC", "DEF"}
            assert summary["analyzed"] == 2
            assert summary["failed"] == 0
            assert summary["pending"] == 0
            assert len(status) == 2


def test_retry_failed_queue_drains_over_multiple_batches():
    universe = pd.DataFrame([{"exchange": "NSE", "symbol": f"S{i}"} for i in range(1005)])
    with tempfile.TemporaryDirectory() as tmp:
        state_file = tmp + "/progress.json"
        def initial_fail(row, market_history):
            return {"status": "failed", "reason": "temporary"}
        with patch.object(se, "STATE_FILE", state_file), patch.object(se, "_load_remote_progress", return_value=None), patch.object(se, "_scan_one_status", initial_fail):
            _, first, _ = se.scan_batch(universe, batch_size=1000, workers=1, market_history=_verified_market_history())
            assert first["failed"] == 1000
            # Scan remaining 5 normally; failed symbols are retained in state.
            _, second, _ = se.scan_batch(universe, batch_size=1000, workers=1, market_history=_verified_market_history())
            assert second["failed"] == 1005
        retry_calls = []
        def retry_success(row, market_history):
            retry_calls.append(row["symbol"])
            return {"status": "analyzed", "result": {"symbol": row["symbol"], "score": 50, "volume_ratio": 1.0, "data_date": "2026-12-07"}, "candidate": True}
        with patch.object(se, "STATE_FILE", state_file), patch.object(se, "_load_remote_progress", return_value=None), patch.object(se, "_scan_one_status", retry_success):
            _, retry1, _ = se.scan_batch(universe, batch_size=1000, retry_failed=True, workers=1, market_history=_verified_market_history())
            assert retry1["analyzed"] == 1000
            _, retry2, _ = se.scan_batch(universe, batch_size=1000, retry_failed=True, workers=1, market_history=_verified_market_history())
            assert retry2["analyzed"] == 1005
        assert len(retry_calls) == 1005


def test_failed_rows_are_not_mixed_into_normal_unscanned_batch():
    universe = pd.DataFrame([{"exchange": "NSE", "symbol": f"T{i}"} for i in range(4)])
    scanned = []
    with tempfile.TemporaryDirectory() as tmp:
        state_file = tmp + "/progress.json"
        def first_batch(row, market_history):
            scanned.append(row["symbol"])
            return {"status": "failed", "reason": "provider error"}
        with patch.object(se, "STATE_FILE", state_file), patch.object(se, "_load_remote_progress", return_value=None), patch.object(se, "_scan_one_status", first_batch):
            _, first, _ = se.scan_batch(universe, batch_size=2, workers=1, market_history=_verified_market_history())
            assert first["processed"] == 2 and first["pending"] == 2
            scanned.clear()
            _, second, _ = se.scan_batch(universe, batch_size=2, workers=1, market_history=_verified_market_history())
            assert set(scanned) == {"T2", "T3"}
            assert second["processed"] == 4 and second["pending"] == 0
            assert second["failed"] == 4
