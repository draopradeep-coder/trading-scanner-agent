"""Official NSE and BSE cash-market UDiFF bhavcopy history.

The scanner downloads one exchange-wide file per exchange/trading date, then
builds per-security daily OHLCV histories locally. It never requests prices
from a third-party ticker service or makes one request per stock.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from io import BytesIO
from pathlib import Path
from zipfile import BadZipFile, ZipFile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import pandas as pd
import requests

CACHE_DIR = Path(".market_data_cache")
NSE_URL = (
    "https://nsearchives.nseindia.com/content/cm/"
    "BhavCopy_NSE_CM_0_0_0_{yyyymmdd}_F_0000.csv.zip"
)
BSE_URL = (
    "https://www.bseindia.com/download/BhavCopy/Equity/"
    "BhavCopy_BSE_CM_0_0_0_{yyyymmdd}_F_0000.CSV"
)
NSE_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/125 Safari/537.36",
    "Accept": "application/zip,text/csv,*/*",
    "Referer": "https://www.nseindia.com/all-reports",
}
BSE_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/125 Safari/537.36",
    "Accept": "text/csv,*/*",
    "Origin": "https://www.bseindia.com",
    "Referer": "https://www.bseindia.com/markets/marketinfo/bhavcopy",
}


class ExchangeDataError(RuntimeError):
    """Raised when official exchange bhavcopy data cannot be loaded."""


def nse_archive_url(trade_date: date) -> str:
    return NSE_URL.format(yyyymmdd=trade_date.strftime("%Y%m%d"))


def bse_archive_url(trade_date: date) -> str:
    return BSE_URL.format(yyyymmdd=trade_date.strftime("%Y%m%d"))


def _first_column(columns, candidates):
    upper = {str(column).strip().upper(): column for column in columns}
    for candidate in candidates:
        if candidate.upper() in upper:
            return upper[candidate.upper()]
    return None


def normalize_exchange_bhavcopy(raw: pd.DataFrame, exchange: str, trade_date: date) -> pd.DataFrame:
    """Normalize official UDiFF exchange file into Date/Symbol/OHLCV rows."""
    exchange = exchange.upper()
    if exchange not in ("NSE", "BSE"):
        raise ExchangeDataError(f"Unsupported exchange: {exchange}")

    symbol_candidates = (
        ("TckrSymb", "Symbol", "SYMBOL") if exchange == "NSE"
        else ("FinInstrmId", "ScripCode", "SC_CODE", "SCRIP_CD", "TckrSymb")
    )
    symbol_col = _first_column(raw.columns, symbol_candidates)
    date_col = _first_column(raw.columns, ("TradDt", "BizDt", "Date"))
    series_col = _first_column(raw.columns, ("SctySrs", "Series", "SCRIP_GROUP"))
    instrument_type_col = _first_column(raw.columns, ("FinInstrmTp", "InstrumentType", "Instrument Type"))
    isin_col = _first_column(raw.columns, ("ISIN", "ISINCode", "ISIN Code"))
    aliases = {
        "Open": ("OpnPric", "Open", "OPEN"),
        "High": ("HghPric", "High", "HIGH"),
        "Low": ("LwPric", "Low", "LOW"),
        "Close": ("ClsPric", "Close", "CLOSE"),
        "Volume": ("TtlTradgVol", "TotTrdQty", "TotalTradedQuantity", "Volume", "VOL"),
    }
    fields = {name: _first_column(raw.columns, choices) for name, choices in aliases.items()}
    missing = [name for name, col in [("symbol", symbol_col), ("date", date_col), *fields.items()] if col is None]
    if missing:
        raise ExchangeDataError(
            f"{exchange} UDiFF file missing required fields: {', '.join(missing)}; "
            f"received columns: {', '.join(map(str, raw.columns[:35]))}"
        )

    out = pd.DataFrame()
    out["Symbol"] = raw[symbol_col].astype(str).str.strip().str.upper()
    if exchange == "BSE":
        numeric_codes = pd.to_numeric(raw[symbol_col], errors="coerce")
        whole_codes = numeric_codes.notna() & (numeric_codes % 1 == 0)
        out.loc[whole_codes, "Symbol"] = numeric_codes.loc[whole_codes].astype("int64").astype(str)
    out["Date"] = pd.to_datetime(raw[date_col], errors="coerce")
    # A successful HTTP 200 is not proof that the requested archive was served.
    # NSE/BSE/CDN caches have occasionally returned an older day's payload for
    # a newer date-specific URL. Reject it rather than relabel stale prices.
    observed_dates = set(out["Date"].dropna().dt.date)
    if observed_dates != {trade_date}:
        observed = ", ".join(sorted(day.isoformat() for day in observed_dates)) or "no valid dates"
        raise ExchangeDataError(
            f"{exchange} archive date mismatch: requested {trade_date.isoformat()}, "
            f"received {observed}"
        )
    def metadata_values(column):
        if column is None:
            return pd.Series("", index=raw.index, dtype="object")
        values = raw[column].fillna("").astype(str).str.strip().str.upper()
        return values.replace({"NAN": "", "NONE": "", "NULL": ""})

    out["Series"] = metadata_values(series_col)
    out["InstrumentType"] = metadata_values(instrument_type_col)
    out["ISIN"] = metadata_values(isin_col)
    for name, column in fields.items():
        out[name] = pd.to_numeric(raw[column], errors="coerce")
    out = out.dropna(subset=["Date", "Open", "High", "Low", "Close", "Volume"])
    out = out[out["Symbol"].ne("") & ~out["Symbol"].isin(["NAN", "NONE", "NULL"])]
    out = out[
        (out["Open"] > 0) & (out["High"] > 0) & (out["Low"] > 0)
        & (out["Close"] > 0) & (out["Volume"] >= 0)
        # Reject internally impossible OHLC bars, but retain valid large gaps:
        # those may be real market moves or corporate actions and need review.
        & (out["High"] >= out[["Open", "Close", "Low"]].max(axis=1))
        & (out["Low"] <= out[["Open", "Close", "High"]].min(axis=1))
    ]
    # Prefer EQ rows where a symbol has an EQ listing, but retain BE/BZ rows
    # for securities whose current cash series is not EQ.
    if exchange == "NSE":
        eq_symbols = set(out.loc[out["Series"] == "EQ", "Symbol"])
        out = out[(out["Series"] == "EQ") | (~out["Symbol"].isin(eq_symbols))]
    out["Exchange"] = exchange
    return out[[
        "Exchange", "Symbol", "Date", "Open", "High", "Low", "Close", "Volume",
        "Series", "InstrumentType", "ISIN",
    ]].drop_duplicates(
        ["Exchange", "Symbol", "Date"], keep="last"
    )


def _read_nse(payload: bytes) -> pd.DataFrame:
    if not payload.startswith(b"PK"):
        raise ExchangeDataError("NSE response was not a ZIP archive.")
    try:
        with ZipFile(BytesIO(payload)) as archive:
            names = [name for name in archive.namelist() if name.lower().endswith(".csv")]
            if not names:
                raise ExchangeDataError("NSE UDiFF ZIP contains no CSV.")
            with archive.open(names[0]) as handle:
                return pd.read_csv(handle, low_memory=False)
    except BadZipFile as exc:
        raise ExchangeDataError("NSE returned a corrupt UDiFF ZIP.") from exc


def _download_day(session: requests.Session, exchange: str, trade_date: date) -> pd.DataFrame | None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_path = CACHE_DIR / f"{exchange}_{trade_date:%Y%m%d}.csv"
    if cache_path.exists():
        try:
            raw = pd.read_csv(cache_path, low_memory=False)
            return normalize_exchange_bhavcopy(raw, exchange, trade_date)
        except Exception:
            cache_path.unlink(missing_ok=True)

    url = nse_archive_url(trade_date) if exchange == "NSE" else bse_archive_url(trade_date)
    headers = NSE_HEADERS if exchange == "NSE" else BSE_HEADERS
    last_error = None
    for attempt in range(2):
        try:
            response = session.get(url, headers=headers, timeout=35)
            if response.status_code == 404:
                return None
            response.raise_for_status()
            if exchange == "NSE":
                raw = _read_nse(response.content)
            else:
                if response.content[:2] == b"PK":
                    with ZipFile(BytesIO(response.content)) as archive:
                        names = [name for name in archive.namelist() if name.lower().endswith(".csv")]
                        if not names:
                            raise ExchangeDataError("BSE UDiFF archive contains no CSV.")
                        with archive.open(names[0]) as handle:
                            raw = pd.read_csv(handle, low_memory=False)
                else:
                    raw = pd.read_csv(BytesIO(response.content), low_memory=False)
            # Cache raw official rows, not normalized rows, so schema fixes can
            # be applied without redownloading the exchange archive.
            raw.to_csv(cache_path, index=False)
            return normalize_exchange_bhavcopy(raw, exchange, trade_date)
        except (requests.RequestException, pd.errors.ParserError, ValueError, OSError, ExchangeDataError) as exc:
            last_error = exc
            if attempt == 0:
                time.sleep(1.0)
    raise ExchangeDataError(
        f"{exchange} bhavcopy {trade_date:%Y-%m-%d} failed: "
        f"{type(last_error).__name__}: {last_error}"
    )


def load_exchange_history(
    lookback_calendar_days: int = 365,
    minimum_sessions: int = 160,
    today: date | None = None,
) -> dict[str, pd.DataFrame]:
    """Return per-stock official daily OHLCV history keyed by EXCHANGE:SYMBOL.

    Downloads exchange-wide daily files and caches them locally. The default
    loads up to 160 recent trading dates (within a 365-day calendar window),
    giving thinly traded and recently listed securities more chances to reach
    the scanner's 55-valid-session indicator requirement.
    """
    end_date = today or datetime.now().date()
    start_date = end_date - timedelta(days=max(lookback_calendar_days, 90))
    dates = []
    current = end_date
    while current >= start_date:
        if current.weekday() < 5:
            dates.append(current)
        current -= timedelta(days=1)

    frames = {"NSE": [], "BSE": []}
    session_dates = {"NSE": set(), "BSE": set()}
    failures = {"NSE": [], "BSE": []}

    def download_one(exchange: str, trade_date: date):
        # Each worker owns its Session; requests.Session is not shared across
        # threads. Small date batches bound excess downloads after an exchange
        # has reached the requested history depth.
        with requests.Session() as day_session:
            return _download_day(day_session, exchange, trade_date)

    # Exchange archives are independent. Fetch five weekdays at a time with a
    # small worker pool instead of serially waiting on every holiday/404 URL.
    # At most five surplus dates per exchange are downloaded in the final batch.
    batch_size = 5
    with ThreadPoolExecutor(max_workers=6) as pool:
        for offset in range(0, len(dates), batch_size):
            batch_dates = dates[offset:offset + batch_size]
            pending = {}
            for trade_date in batch_dates:
                for exchange in ("NSE", "BSE"):
                    if len(session_dates[exchange]) < minimum_sessions:
                        future = pool.submit(download_one, exchange, trade_date)
                        pending[future] = exchange
            for future in as_completed(pending):
                exchange = pending[future]
                try:
                    frame = future.result()
                    if frame is not None and not frame.empty:
                        frames[exchange].append(frame)
                        session_dates[exchange].add(pd.Timestamp(frame["Date"].max()).date())
                except Exception as exc:
                    failures[exchange].append(str(exc))
            if all(len(session_dates[name]) >= minimum_sessions for name in ("NSE", "BSE")):
                break

    insufficient = {
        name: len(session_dates[name]) for name in ("NSE", "BSE")
        if len(session_dates[name]) < minimum_sessions
    }
    if insufficient:
        details = "; ".join(
            f"{name}: {count}/{minimum_sessions} trading dates"
            for name, count in insufficient.items()
        )
        recent_failures = " | ".join(
            message for name in insufficient for message in failures[name][-3:]
        )
        raise ExchangeDataError(
            "Insufficient official exchange history; scanner will not fall back "
            f"to third-party price feeds. {details}. {recent_failures}"
        )

    history: dict[str, pd.DataFrame] = {}
    for exchange, parts in frames.items():
        combined = pd.concat(parts, ignore_index=True)
        combined = combined.sort_values(["Symbol", "Date"]).drop_duplicates(
            ["Symbol", "Date"], keep="last"
        )
        for symbol, group in combined.groupby("Symbol", sort=False):
            history[f"{exchange}:{str(symbol).strip().upper()}"] = group.reset_index(drop=True)
    return history
