"""Official NSE daily index archive client (no third-party price feed)."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path
import time

import pandas as pd
import requests

ARCHIVE_URL = "https://archives.nseindia.com/content/indices/ind_close_all_{date}.csv"
CACHE_DIR = Path(".market_data_cache") / "nse_index_archives"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/125 Safari/537.36",
    "Accept": "text/csv,text/plain,*/*",
    "Referer": "https://www.nseindia.com/",
}
INDEX_NAMES = {
    "NIFTY 50": "Nifty 50",
    "NIFTY BANK": "Nifty Bank",
    "BANK NIFTY": "Nifty Bank",
}
_COLUMNS = {
    "Index Name": "Index",
    "Index Date": "Date",
    "Open Index Value": "Open",
    "High Index Value": "High",
    "Low Index Value": "Low",
    "Closing Index Value": "Close",
}


class NiftyIndicesError(RuntimeError):
    pass


def _read_archive(day: date, session: requests.Session) -> pd.DataFrame:
    """Read one official NSE all-indices daily archive, using a local CSV cache."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_file = CACHE_DIR / f"ind_close_all_{day:%d%m%Y}.csv"
    if cache_file.exists():
        try:
            raw = cache_file.read_text(encoding="utf-8-sig")
            return pd.read_csv(pd.io.common.StringIO(raw))
        except Exception:
            cache_file.unlink(missing_ok=True)

    url = ARCHIVE_URL.format(date=day.strftime("%d%m%Y"))
    response = session.get(url, timeout=20)
    if response.status_code == 404:
        return pd.DataFrame()
    response.raise_for_status()
    content_type = (response.headers.get("Content-Type") or "").lower()
    if "html" in content_type or not response.text.lstrip().startswith("Index Name"):
        # NSE sometimes returns an HTML access/maintenance page with HTTP 200.
        return pd.DataFrame()
    cache_file.write_text(response.text, encoding="utf-8")
    return pd.read_csv(pd.io.common.StringIO(response.text))


def fetch_index_history(
    index_name: str, start: date | None = None, end: date | None = None
) -> pd.DataFrame:
    """Fetch official NSE daily index OHLC from dated archive CSV files."""
    end = end or date.today()
    start = start or (end - timedelta(days=180))
    if start > end:
        raise ValueError("start date must not be after end date.")
    if (end - start).days > 365:
        raise ValueError("NSE daily index archive requests are limited to 365 calendar days.")
    requested = str(index_name).strip().upper()
    archive_name = INDEX_NAMES.get(requested)
    if not archive_name:
        raise ValueError(f"Unsupported NSE index: {index_name}. Supported: NIFTY 50, NIFTY BANK.")

    session = requests.Session()
    session.headers.update(HEADERS)
    collected = []
    errors = []
    day = start
    while day <= end:
        if day.weekday() < 5:
            try:
                daily = _read_archive(day, session)
                if not daily.empty:
                    daily.columns = [str(c).strip() for c in daily.columns]
                    required = set(_COLUMNS)
                    if required.issubset(daily.columns):
                        selected = daily.loc[
                            daily["Index Name"].astype(str).str.strip().str.casefold()
                            == archive_name.casefold(),
                            list(_COLUMNS),
                        ].rename(columns=_COLUMNS)
                        if not selected.empty:
                            selected["Date"] = pd.to_datetime(
                                selected["Date"], format="%d-%m-%Y", errors="coerce"
                            )
                            for col in ("Open", "High", "Low", "Close"):
                                selected[col] = pd.to_numeric(selected[col], errors="coerce")
                            selected = selected.dropna(subset=["Date", "Close"])
                            if not selected.empty:
                                collected.append(selected)
            except (requests.RequestException, pd.errors.ParserError, OSError) as exc:
                errors.append(f"{day:%d-%m-%Y}: {type(exc).__name__}: {exc}")
            # Be polite to the public archive; cached days do not incur a request.
            time.sleep(0.04)
        day += timedelta(days=1)

    if not collected:
        detail = f" Latest retrieval issue: {errors[-1]}" if errors else ""
        raise NiftyIndicesError(
            f"No official NSE archive rows found for {archive_name} from {start} to {end}.{detail}"
        )
    frame = pd.concat(collected, ignore_index=True)
    frame["Index"] = requested
    frame = frame.drop_duplicates(subset=["Date"]).sort_values("Date")
    return frame[["Index", "Date", "Open", "High", "Low", "Close"]].reset_index(drop=True)
