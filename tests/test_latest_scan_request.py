from types import SimpleNamespace

import latest_scan_request


def test_manual_scan_requires_github_token(monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.setattr(latest_scan_request.st, "secrets", {}, raising=False)
    ok, message = latest_scan_request.request_latest_scan()
    assert not ok
    assert "GITHUB_TOKEN" in message


def test_manual_scan_dispatches_workflow(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "test-token")
    latest_scan_request.st.session_state.pop("latest_scan_dispatch_at", None)
    calls = {}

    def fake_post(url, **kwargs):
        calls["url"] = url
        calls.update(kwargs)
        return SimpleNamespace(status_code=204)

    monkeypatch.setattr(latest_scan_request.requests, "post", fake_post)
    ok, message = latest_scan_request.request_latest_scan()

    assert ok
    assert calls["json"] == {"ref": "main"}
    assert calls["headers"]["Authorization"] == "Bearer test-token"
    assert "scan queued" in message.lower()


def test_manual_scan_cooldown_prevents_duplicate_dispatch(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "test-token")
    latest_scan_request.st.session_state["latest_scan_dispatch_at"] = 1000.0
    monkeypatch.setattr(latest_scan_request.time, "time", lambda: 1001.0)

    def unexpected_post(*args, **kwargs):
        raise AssertionError("Should not dispatch during cooldown")

    monkeypatch.setattr(latest_scan_request.requests, "post", unexpected_post)
    ok, message = latest_scan_request.request_latest_scan()
    assert not ok
    assert "already been requested" in message
