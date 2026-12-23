"""Read-only mobile API that reuses TraderPrp's canonical scanner snapshot.

Run from the repository root with:
    uvicorn api.main:app --host 0.0.0.0 --port 8000
"""
from __future__ import annotations

import os
from datetime import datetime
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from snapshot_adapter import SOURCE, load_official_snapshot

app = FastAPI(
    title="TraderPrp API",
    version="1.0.0",
    description="Read-only mobile access to the existing official NSE/BSE scanner.",
)

# Native Android does not need CORS, but this permits a future first-party PWA.
allowed_origins = [
    origin.strip()
    for origin in os.getenv("TRADERPRP_ALLOWED_ORIGINS", "").split(",")
    if origin.strip()
]
if allowed_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_methods=["GET"],
        allow_headers=["Authorization", "Content-Type"],
    )


def _is_latest_session(scan_date: str) -> bool:
    """Use the same market-session freshness rule as the existing dashboard."""
    from trade_plan_helpers import _is_latest_completed_session
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    return bool(_is_latest_completed_session(scan_date, today))


def _snapshot_or_503() -> dict:
    """Fail closed; never manufacture recommendations or revive a local stale file."""
    try:
        snapshot = load_official_snapshot()
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail={"code": "SNAPSHOT_UNAVAILABLE", "message": "Verified scanner snapshot is unavailable."},
        ) from exc
    if (
        not isinstance(snapshot, dict)
        or snapshot.get("source") != SOURCE
        or snapshot.get("data_type") != "official_eod"
        or not snapshot.get("scan_date")
        or not snapshot.get("last_updated")
    ):
        raise HTTPException(
            status_code=503,
            detail={"code": "SNAPSHOT_UNAVAILABLE", "message": "Verified scanner snapshot is unavailable."},
        )
    try:
        if not _is_latest_session(str(snapshot["scan_date"])):
            raise HTTPException(
                status_code=503,
                detail={"code": "STALE_SCAN", "message": "The scanner snapshot is not from the latest completed trading session."},
            )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail={"code": "SCAN_DATE_UNVERIFIED", "message": "Could not verify the latest completed market session."},
        ) from exc
    return snapshot


def _price(row: dict) -> float | None:
    try:
        value = float(str(row.get("Price", row.get("Current price", ""))).replace(",", "").replace("₹", "").strip())
        return value if value > 0 else None
    except (TypeError, ValueError):
        return None


def _budget_rows(rows: list, budget: str | None) -> list[dict]:
    # Keep the existing dashboard's cumulative price-cap semantics exactly.
    limits = {
        None: None,
        "under_500": ("max", 500.0),
        "under_1000": ("max", 1000.0),
        "under_2000": ("max", 2000.0),
        "above_2000": ("min", 2000.0),
    }
    rule = limits[budget]
    result = []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        if rule is None:
            result.append(row)
            continue
        price = _price(row)
        if price is None:
            continue
        mode, threshold = rule
        if (mode == "max" and price < threshold) or (mode == "min" and price > threshold):
            result.append(row)
    return result


@app.get("/v1/health")
def health() -> dict:
    return {"status": "ok", "service": "traderprp-api", "api_version": "v1"}


@app.get("/v1/snapshot")
def get_snapshot() -> dict:
    snapshot = _snapshot_or_503()
    coverage = snapshot.get("coverage") or {}
    return {
        "scan_date": snapshot["scan_date"],
        "source": snapshot["source"],
        "data_type": snapshot["data_type"],
        "last_updated": snapshot["last_updated"],
        "scan_status": snapshot.get("scan_status", "unknown"),
        "coverage": {
            "universe": coverage.get("Universe", 0),
            "nse_stocks": coverage.get("NSE stocks", 0),
            "bse_stocks": coverage.get("BSE stocks", 0),
            "analysed": coverage.get("Analysed", 0),
            "failed": coverage.get("Failed", 0),
            "pending": coverage.get("Pending", 0),
        },
        "intraday": (snapshot.get("intraday") or [])[:10],
        "intraday_approved": (snapshot.get("intraday_approved") or [])[:10],
        "intraday_developing": (snapshot.get("intraday_developing") or [])[:10],
        "intraday_watchlist": (snapshot.get("intraday_watchlist") or [])[:10],
        "swing": (snapshot.get("swing") or [])[:10],
        "intraday_budget_pool": snapshot.get("intraday_budget_pool") or [],
        "swing_budget_pool": snapshot.get("swing_budget_pool") or [],
        "disclaimer": "Official NSE/BSE end-of-day research data; not live entry signals.",
    }


@app.get("/v1/recommendations")
def recommendations(
    kind: Literal["intraday", "swing"] = Query(...),
    budget: Literal["under_500", "under_1000", "under_2000", "above_2000"] | None = Query(default=None),
) -> dict:
    snapshot = _snapshot_or_503()
    source_rows = snapshot.get(f"{kind}_budget_pool") or snapshot.get(kind) or []
    filtered = _budget_rows(source_rows, budget)
    return {
        "kind": kind,
        "budget": budget,
        "scan_date": snapshot["scan_date"],
        "source": snapshot["source"],
        "data_type": snapshot["data_type"],
        "last_updated": snapshot["last_updated"],
        "price_reference": "official daily close",
        "recommendations": filtered[:10],
        "disclaimer": "EOD reference levels are not live entry signals.",
    }
