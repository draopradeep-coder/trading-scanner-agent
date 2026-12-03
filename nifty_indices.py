"""Official NSE Indices historical daily OHLC client."""
from __future__ import annotations

from datetime import date, timedelta
import json

import pandas as pd
import requests

BASE_URL = "https://www.niftyindices.com/Backpage.aspx/getHistoricaldatatabletoString"
HEADERS = {
    "Content-Type": "application/json; charset=utf-8",
    "Origin": "https://www.niftyindices.com",
    "Referer": "https://www.niftyindices.com/reports/historical-data",
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/125 Safari/537.36",
}


class NiftyIndicesError(RuntimeError):
    pass


def fetch_index_history(index_name: str, start: date | None = None, end: date | None = None) -> pd.DataFrame:
    """Fetch historical price-return index OHLC from the official NSE Indices site."""
    end = end or date.today()
    start = start or (end - timedelta(days=180))
    if (end - start).days > 365:
        raise ValueError("NSE Indices historical endpoint accepts at most 365 days per request.")
    name = str(index_name).strip().upper()
    if not name:
        raise ValueError("Index name is required.")
    cinfo = (
        "{'name':'" + name + "','startDate':'" + start.strftime("%d %b %Y")
        + "','endDate':'" + end.strftime("%d %b %Y")
        + "','indexName':'" + name + "'}"
    )
    try:
        response = requests.post(
            BASE_URL, headers=HEADERS, json={"cinfo": cinfo}, timeout=35
        )
        response.raise_for_status()
        payload = response.json()
        inner = payload.get("d", "[]")
        rows = json.loads(inner) if isinstance(inner, str) else inner
        if not isinstance(rows, list) or not rows:
            raise NiftyIndicesError(f"No official historical index rows returned for {name}.")
        frame = pd.DataFrame(rows)
        date_col = "HistoricalDate" if "HistoricalDate" in frame.columns else "Date"
        if date_col not in frame.columns or "CLOSE" not in frame.columns:
            raise NiftyIndicesError(
                f"Unexpected official index schema for {name}: {', '.join(map(str, frame.columns))}"
            )
        frame["Date"] = pd.to_datetime(frame[date_col], format="%d %b %Y", errors="coerce")
        for col in ("OPEN", "HIGH", "LOW", "CLOSE"):
            if col in frame.columns:
                frame[col.title()] = pd.to_numeric(frame[col], errors="coerce")
        frame = frame.dropna(subset=["Date", "Close"]).sort_values("Date")
        if frame.empty:
            raise NiftyIndicesError(f"Official index history for {name} contained no valid closes.")
        frame["Index"] = name
        return frame[["Index", "Date", "Open", "High", "Low", "Close"]].reset_index(drop=True)
    except NiftyIndicesError:
        raise
    except Exception as exc:
        raise NiftyIndicesError(f"Official NSE Indices request failed for {name}: {type(exc).__name__}: {exc}") from exc
