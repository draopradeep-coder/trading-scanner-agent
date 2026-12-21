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


def _github_token() -> str:
    """Read a narrowly scoped token from Streamlit secrets or environment."""
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        return token
    try:
        return str(st.secrets.get("GITHUB_TOKEN", "")).strip()
    except Exception:
        return ""


def request_latest_scan() -> tuple[bool, str]:
    """Queue the existing full scanner workflow; never pretend cached rows are new."""
    token = _github_token()
    if not token:
        return False, (
            "Manual scanning is not configured yet. Add GITHUB_TOKEN to Streamlit "
            "Cloud → App settings → Secrets. The token needs Actions: write permission "
            "for draopradeep-coder/trading-scanner-agent. Then retry this button."
        )

    now = time.time()
    previous = float(st.session_state.get("latest_scan_dispatch_at", 0) or 0)
    remaining = int(COOLDOWN_SECONDS - (now - previous))
    if remaining > 0:
        return False, (
            f"A manual scan was already requested in this session. Please wait "
            f"{remaining // 60 + 1} minute(s) before requesting another. "
            f"Check progress: {ACTIONS_RUNS_URL}"
        )

    try:
        response = requests.post(
            WORKFLOW_DISPATCH_URL,
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {token}",
                "X-GitHub-Api-Version": "2022-11-28",
            },
            json={"ref": "main"},
            timeout=(5, 20),
        )
    except requests.RequestException as exc:
        return False, f"Could not contact GitHub Actions: {exc}"

    if response.status_code == 204:
        st.session_state["latest_scan_dispatch_at"] = now
        return True, (
            "Fresh NSE+BSE scan queued successfully. The existing recommendations "
            "remain labelled with their current scan date until the full scan finishes "
            "and publishes a verified checkpoint. Check scan progress in GitHub Actions."
        )
    if response.status_code in (401, 403):
        return False, (
            "GitHub rejected the token. Check that GITHUB_TOKEN is valid and has "
            "Actions: write permission for this repository."
        )
    if response.status_code == 404:
        return False, (
            "GitHub could not find the scanner workflow or the token cannot access it. "
            "Confirm the repository and workflow permissions."
        )
    return False, (
        f"GitHub Actions did not accept the scan request (HTTP {response.status_code}). "
        f"Please check: {ACTIONS_RUNS_URL}"
    )
