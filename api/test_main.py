from fastapi.testclient import TestClient

from api import main


def sample_snapshot():
    return {
        "scan_date": "2026-12-22",
        "source": main.SOURCE,
        "data_type": "official_eod",
        "last_updated": "2026-12-22T18:00:00+05:30",
        "scan_status": "complete",
        "coverage": {"Universe": 100, "NSE stocks": 60, "BSE stocks": 40,
                     "Analysed": 90, "Failed": 10, "Pending": 0},
        "intraday": [],
        "swing": [],
        "intraday_budget_pool": [
            {"Symbol": "A", "Price": 450},
            {"Symbol": "B", "Price": 750},
            {"Symbol": "C", "Price": 1500},
            {"Symbol": "D", "Price": 2500},
        ],
        "swing_budget_pool": [
            {"Symbol": "E", "Price": 450},
            {"Symbol": "F", "Price": 750},
        ],
    }


def test_health():
    response = TestClient(main.app).get("/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_snapshot_uses_verified_official_source(monkeypatch):
    monkeypatch.setattr(main, "load_official_snapshot", sample_snapshot)
    monkeypatch.setattr(main, "_is_latest_session", lambda scan_date: True)
    response = TestClient(main.app).get("/v1/snapshot")
    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "NSE+BSE official UDiFF bhavcopy"
    assert body["coverage"]["analysed"] == 90
    assert body["data_type"] == "official_eod"


def test_budget_filters_match_dashboard_cumulative_caps(monkeypatch):
    monkeypatch.setattr(main, "load_official_snapshot", sample_snapshot)
    monkeypatch.setattr(main, "_is_latest_session", lambda scan_date: True)
    client = TestClient(main.app)
    under_1000 = client.get("/v1/recommendations?kind=intraday&budget=under_1000").json()
    above_2000 = client.get("/v1/recommendations?kind=intraday&budget=above_2000").json()
    assert [row["Symbol"] for row in under_1000["recommendations"]] == ["A", "B"]
    assert [row["Symbol"] for row in above_2000["recommendations"]] == ["D"]


def test_missing_snapshot_fails_closed(monkeypatch):
    monkeypatch.setattr(main, "load_official_snapshot", lambda: None)
    response = TestClient(main.app).get("/v1/snapshot")
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "SNAPSHOT_UNAVAILABLE"



def test_stale_scan_fails_closed(monkeypatch):
    monkeypatch.setattr(main, "load_official_snapshot", sample_snapshot)
    monkeypatch.setattr(main, "_is_latest_session", lambda scan_date: False)
    response = TestClient(main.app).get("/v1/snapshot")
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "STALE_SCAN"
