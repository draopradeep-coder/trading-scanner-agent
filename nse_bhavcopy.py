"""Official NSE CM UDiFF bhavcopy downloader and normalizer.

Downloads one exchange-wide daily archive, never one request per symbol.
The caller is responsible for caching the returned daily DataFrame.
"""
from __future__ import annotations

from datetime import date
from io import BytesIO
from zipfile import BadZipFile, ZipFile
import time

import pandas as pd
import requests

ARCHIVE_URL = (
    "https://nsearchives.nseindia.com/content/cm/"
    "BhavCopy_NSE_CM_0_0_0_{yyyymmdd}_F_0000.csv.zip"
)
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.nseindia.com/all-reports",
}


class NSEDataError(RuntimeError):
    """Raised when NSE archive data is unavailable or invalid."""


def archive_url(trade_date: date) -> str:
    return ARCHIVE_URL.format(yyyymmdd=trade_date.strftime("%Y%m%d"))


def normalize_bhavcopy(raw: pd.DataFrame) -> pd.DataFrame:
    """Return standard OHLCV rows from a NSE UDiFF CM bhavcopy."""
    aliases = {
        "TradDt": "Date",
        "BizDt": "Date",
        "TckrSymb": "Symbol",
        "SctySrs": "Series",
        "OpnPric": "Open",
        "HghPric": "High",
        "LwPric": "Low",
        "ClsPric": "Close",
        "TtlTradgVol": "Volume",
        "ISIN": "ISIN",
    }
    missing = [name for name in ("TckrSymb", "SctySrs", "OpnPric",
                                  "HghPric", "LwPric", "ClsPric",
                                  "TtlTradgVol") if name not in raw.columns]
    if missing:
        raise NSEDataError("NSE UDiFF archive missing columns: " + ", ".join(missing))

    date_col = "TradDt" if "TradDt" in raw.columns else "BizDt"
    selected = [date_col, "TckrSymb", "SctySrs", "OpnPric",
                "HghPric", "LwPric", "ClsPric", "TtlTradgVol"]
    if "ISIN" in raw.columns:
        selected.append("ISIN")
    out = raw.loc[:, selected].rename(columns=aliases).copy()
    out["Symbol"] = out["Symbol"].astype(str).str.strip().str.upper()
    out["Series"] = out["Series"].astype(str).str.strip().str.upper()
    out["Date"] = pd.to_datetime(out["Date"], errors="coerce")
    for col in ("Open", "High", "Low", "Close", "Volume"):
        out[col] = pd.to_numeric(out[col], errors="coerce")
    out = out.dropna(subset=["Date", "Symbol", "Open", "High", "Low", "Close", "Volume"])
    out = out[(out["Symbol"] != "") & (out["Symbol"] != "NAN")]
    # EQ is the regular fully-paid cash-equity series. Keep other series
    # available to downstream callers rather than silently discarding them.
    out = out[(out["Open"] > 0) & (out["High"] > 0) &
              (out["Low"] > 0) & (out["Close"] > 0) & (out["Volume"] >= 0)]
    return out.sort_values(["Symbol", "Series", "Date"]).reset_index(drop=True)


def download_bhavcopy(trade_date: date, session: requests.Session | None = None,
                      retries: int = 2) -> pd.DataFrame:
    """Download and parse one official NSE cash-market UDiFF archive."""
    client = session or requests.Session()
    headers = dict(HEADERS)
    last_error = None
    for attempt in range(max(1, retries)):
        try:
            response = client.get(archive_url(trade_date), headers=headers, timeout=30)
            if response.status_code == 404:
                raise NSEDataError(f"No NSE bhavcopy published for {trade_date.isoformat()}")
            response.raise_for_status()
            payload = response.content
            if not payload.startswith(b"PK"):
                raise NSEDataError(
                    f"NSE returned a non-ZIP response for {trade_date.isoformat()} "
                    f"(HTTP {response.status_code})"
                )
            with ZipFile(BytesIO(payload)) as archive:
                csv_names = [n for n in archive.namelist() if n.lower().endswith(".csv")]
                if not csv_names:
                    raise NSEDataError("NSE bhavcopy ZIP contains no CSV file")
                with archive.open(csv_names[0]) as stream:
                    raw = pd.read_csv(stream, low_memory=False)
            frame = normalize_bhavcopy(raw)
            if frame.empty:
                raise NSEDataError("NSE bhavcopy contained no valid OHLCV rows")
            return frame
        except NSEDataError:
            raise
        except (requests.RequestException, BadZipFile, pd.errors.ParserError,
                OSError, ValueError) as exc:
            last_error = exc
            if attempt + 1 < max(1, retries):
                time.sleep(1.5 * (attempt + 1))
    raise NSEDataError(f"NSE archive download failed: {type(last_error).__name__}: {last_error}")
