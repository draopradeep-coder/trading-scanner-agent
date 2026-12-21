"""Trigger an on-demand official NSE/BSE scan from the Streamlit dashboard."""
from __future__ import annotations

import os
import time

import requests
import streamlit as st

WORKFLOW_DISPATCH_URL = (
    "https://api.github.com/repos/draopradeep-coder/trading-scanner-agent/"
    "actions/workflows/background-scan.yml/dispatches"
)
ACTIONS_RUNS_URL = (
    "https://github.com/draopradeep-coder/trading-scanner-agent/actions/workflows/background-scan.yml"
)
COOLDOWN_SECONDS = 900
TOKEN_KEYS = ("GITHUB_TOKEN", "GH_TOKEN", "GITHUB_PAT")


def _github_token() -> str:
    """Read the GitHub token from Streamlit Cloud secrets or environment."""
    for key in TOKEN_KEYS:
        token = os.environ.get(key, "").strip()
        if token:
            return token
    try:
        for key in TOKEN_KEYS:
            token = str(st.secrets.get(key, "")).strip()
            if token:
                return token
    except Exception:
        # Streamlit raises when no secrets file is configured.
        pass
    return ""


def _github_error(response: requests.Response) -> str:
    """Extract a safe, useful GitHub error without ever exposing credentials."""
    try:
        payload = response.json()
        message = str(payload.get("message", "")).strip() if isinstance(payload, dict) else ""
        errors = payload.get("errors", []) if isinstance(payload, dict) else []
        detail = "; ".join(
            str(item.get("message") or item.get("code") or item)
            for item in errors[:3]
        ) if isinstance(errors, list) else ""
        if detail:
            message = f"{message}: {detail}" if message else detail
    except (ValueError, TypeError):
        message = ""
    return message[:500] or (response.text or "").strip()[:300] or "No error detail returned."


def request_latest_scan() -> tuple[bool, str]:
    """Dispatch the full scan workflow; never claim cached rows are fresh."""
    token = _github_token()
    if not token:
        return False, (
            "GitHub token is missing in Streamlit Cloud. Add a secret named "
            "GITHUB_TOKEN (or GH_TOKEN) with repository access and Actions: write "
            "permission for draopradeep-coder/trading-scanner-agent, then retry."
        )

    now = time.time()
    previous = float(st.session_state.get("latest_scan_dispatch_at", 0) or 0)
    remaining = int(COOLDOWN_SECONDS - (now - previous))
    if remaining > 0:
        return False, (
            f"A scan was already requested in this session. Wait "
            f"{remaining // 60 + 1} minute(s), then check the workflow page: "
            f"{ACTIONS_RUNS_URL}"
        )

    try:
        response = requests.post(
            WORKFLOW_DISPATCH_URL,
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {token}",
                "X-GitHub-Api-Version": "2022-11-28",
                "Content-Type": "application/json",
            },
            json={"ref": "main"},
            timeout=(5, 25),
        )
    except requests.Timeout:
        return False, (
            "GitHub did not respond before the request timed out. Check the Actions "
            f"page before retrying to avoid duplicate scans: {ACTIONS_RUNS_URL}"
        )
    except requests.RequestException as exc:
        return False, f"Could not contact GitHub Actions ({type(exc).__name__}). Check network access and retry."

    if response.status_code == 204:
        st.session_state["latest_scan_dispatch_at"] = now
        return True, (
            "Scan queued: fresh NSE+BSE scan request accepted by GitHub Actions. Existing picks "
            "will remain dated to their current checkpoint until the new scan "
            "publishes a verified result. Track the run below."
        )

    detail = _github_error(response)
    request_id = response.headers.get("X-GitHub-Request-Id", "unavailable")
    if response.status_code == 401:
        explanation = "GitHub rejected the token (401). It may be expired, revoked, or malformed."
    elif response.status_code == 403:
        explanation = (
            "GitHub denied the request (403). The token must have Actions: write "
            "permission and access to this repository. Check fine-grained token "
            "permissions and organization/repository approval."
        )
    elif response.status_code == 404:
        explanation = (
            "GitHub could not access the workflow (404). Confirm token repository "
            "access and that background-scan.yml exists on main."
        )
    elif response.status_code == 422:
        explanation = (
            "GitHub rejected the workflow dispatch (422). Check that the workflow "
            "supports workflow_dispatch and that the requested ref exists."
        )
    else:
        explanation = f"GitHub rejected the workflow dispatch (HTTP {response.status_code})."

    return False, (
        f"{explanation} GitHub detail: {detail} "
        f"(request ID: {request_id}). Workflow page: {ACTIONS_RUNS_URL}"
    )
