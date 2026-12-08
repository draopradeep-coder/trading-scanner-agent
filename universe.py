"""Automatic NSE + BSE listed-equity universe loader for TraderPrp."""
from io import BytesIO
import zipfile
import pandas as pd
import requests

UNIVERSE_BUILD = "BSE v3 · FYERS master fallback · 2026-11-25"

NSE_URL = "https://archives.nseindia.com/content/equities/EQUITY_L.csv"
BSE_API_URL = "https://api.bseindia.com/BseIndiaAPI/api/ListofScripData/w"
BSE_BETA_URL = "https://api.bseindia.com/BseIndiaAPI/api/ListofScripData_new/w"

BSE_FYERS_JSON_URL = "https://public.fyers.in/sym_details/BSE_CM_sym_master.json"
BSE_MASTER_URL = "https://api.infinn.in/BSE_symbols.txt.zip"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/123 Safari/537.36",
    "Accept": "text/csv,application/octet-stream,*/*",
    "Referer": "https://www.nseindia.com/",
}
BSE_HEADERS = {
    "Host": "api.bseindia.com",
    "Referer": "https://www.bseindia.com/",
    "Origin": "https://www.bseindia.com",
    "User-Agent": "Mozilla/5.0 (Windows NT 11.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/155.0.0.0 Safari/537.36",
    "Sec-CH-UA": '"Google Chrome";v="155", "Chromium";v="155", "Not?A_Brand";v="99"',
    "Sec-CH-UA-Mobile": "?0",
    "Sec-CH-UA-Platform": '"Windows"',
    "Sec-Fetch-Site": "same-origin",
    "Accept": "application/json, text/plain, */*",
    "Accept-Encoding": "gzip, deflate, br",
    "Accept-Language": "en-US,en;q=0.9",
    "Cache-Control": "no-cache",
    "Connection": "keep-alive",
}

def _download_csv(url):
    response = requests.get(url, headers=HEADERS, timeout=25)
    response.raise_for_status()
    return pd.read_csv(BytesIO(response.content))

def _clean_columns(df):
    df.columns = [str(c).strip().upper().replace(" ", "_") for c in df.columns]
    return df

def fetch_nse_universe():
    df = _clean_columns(_download_csv(NSE_URL))
    symbol_col = next((c for c in ("SYMBOL", "TICKER") if c in df.columns), None)
    name_col = next((c for c in ("NAME_OF_COMPANY", "COMPANY_NAME") if c in df.columns), None)
    isin_col = next((c for c in ("ISIN", "ISIN_NUMBER") if c in df.columns), None)
    series_col = next((c for c in ("SERIES",) if c in df.columns), None)
    if not symbol_col:
        raise ValueError("NSE symbol column not found in downloaded master.")
    out = pd.DataFrame({
        "symbol": df[symbol_col].astype(str).str.strip(),
        "name": df[name_col].astype(str).str.strip() if name_col else "",
        "isin": df[isin_col].astype(str).str.strip() if isin_col else "",
        "exchange": "NSE",
        "series": df[series_col].astype(str).str.strip() if series_col else "EQ",
    })
    if series_col:
        out = out[out["series"].isin(["EQ", "BE", "BZ"])]
    out = out[out["symbol"].ne("") & out["symbol"].ne("NAN")]
    return out.drop_duplicates(["exchange", "symbol"]).reset_index(drop=True)

def _parse_bse_api_payload(payload):
    if isinstance(payload, dict):
        payload = payload.get("Table", payload.get("data", payload.get("Data", [])))
    if not isinstance(payload, list) or not payload:
        raise ValueError("BSE API returned an empty or unexpected securities response.")
    df = _clean_columns(pd.DataFrame(payload))
    symbol_col = next((c for c in ("SCRIP_CD", "SCRIP_CODE", "SC_CODE", "CODE") if c in df.columns), None)
    # SCRIP_NAME identifies the listed security (including ETFs); ISSUER_NAME
    # can be only the AMC/issuer, e.g. "ICICI Prudential Mutual Fund".
    name_cols = [c for c in (
        "SCRIP_NAME", "SCRIP_FULL_NAME", "SCRIPNAME", "SECURITY_NAME",
        "SECURITYNAME", "NAME_OF_COMPANY", "COMPANY_NAME", "NAME",
        "SCRIP_NM", "LONG_NAME", "ISSUER_NAME", "ISSUER", "ISSUERNAME",
    ) if c in df.columns]
    isin_col = next((c for c in ("ISIN_NUMBER", "ISIN", "ISIN_CODE") if c in df.columns), None)
    group_col = next((c for c in ("GROUP", "SCRIP_GROUP") if c in df.columns), None)
    if not symbol_col:
        raise ValueError("BSE scrip-code field not found in API response: " + ", ".join(df.columns))

    # BSE endpoints vary by version: some return SCRIP_NAME, others ISSUER_NAME.
    # Combine candidate columns row-by-row so a present-but-empty field cannot
    # mask a populated company-name field later in the response.
    company_names = pd.Series("", index=df.index, dtype="object")
    for column in name_cols:
        values = df[column].fillna("").astype(str).str.strip()
        company_names = company_names.mask(company_names.eq("") & values.ne(""), values)
    company_names = company_names.mask(company_names.str.lower().isin(["nan", "none", "null"]), "")

    out = pd.DataFrame({
        "symbol": df[symbol_col].astype(str).str.strip(),
        "name": company_names,
        "isin": df[isin_col].astype(str).str.strip() if isin_col else "",
        "exchange": "BSE",
        "series": df[group_col].astype(str).str.strip() if group_col else "",
    })
    out = out[out["symbol"].ne("") & out["symbol"].ne("NAN")]
    return out.drop_duplicates(["exchange", "symbol"]).reset_index(drop=True)

def _fetch_bse_beta():
    response = requests.get(
        BSE_BETA_URL, headers=BSE_HEADERS,
        params={"Group": "", "Scripcode": "", "segment": "Equity", "status": "Active", "scripName": ""},
        timeout=30,
    )
    response.raise_for_status()
    data = _parse_bse_api_payload(response.json())
    if len(data) < 1000:
        raise ValueError(f"Beta endpoint returned only {len(data)} rows; expected a fuller equity list.")
    data.attrs["source_warning"] = f"BSE loaded from new/Beta API ({len(data)} records)."
    return data

def _fetch_bse_master_fallback():
    """Load BSE cash-equity scrip codes from public daily instrument-master mirrors."""
    mirrors = [BSE_MASTER_URL, "https://api.shoonya.com/BSE_symbols.txt.zip"]
    failures = []
    for url in mirrors:
        try:
            response = requests.get(url, headers={"User-Agent": HEADERS["User-Agent"], "Accept": "application/octet-stream,*/*", "Referer": "https://www.bseindia.com/"}, timeout=45)
            response.raise_for_status()
            with zipfile.ZipFile(BytesIO(response.content)) as archive:
                csv_names = [name for name in archive.namelist() if name.lower().endswith((".csv", ".txt"))]
                if not csv_names:
                    raise ValueError("archive contains no CSV/TXT master file")
                with archive.open(csv_names[0]) as master_file:
                    df = pd.read_csv(master_file, dtype=str)
            df.columns = [str(column).strip() for column in df.columns]
            required = {"Token", "Symbol", "Instrument"}
            if not required.issubset(df.columns):
                raise ValueError("unexpected master schema: " + ", ".join(df.columns))
            token = pd.to_numeric(df["Token"], errors="coerce")
            instrument = df["Instrument"].fillna("").astype(str).str.strip().str.upper()
            equity = df[token.between(500000, 599999) & ~instrument.isin(["F", "G"])].copy()
            equity["Token"] = token.loc[equity.index].astype("int64").astype(str)
            out = pd.DataFrame({
                "symbol": equity["Token"].str.strip(), "name": equity["Symbol"].fillna("").astype(str).str.strip(),
                "isin": "", "exchange": "BSE", "series": equity["Instrument"].fillna("").astype(str).str.strip(),
            })
            out = out[out["symbol"].ne("") & out["name"].ne("")]
            out = out.drop_duplicates(["exchange", "symbol"]).reset_index(drop=True)
            if len(out) < 1000:
                raise ValueError(f"only {len(out)} eligible equity scrips found")
            out.attrs["source_warning"] = f"BSE master loaded from {url}"
            return out
        except Exception as exc:
            failures.append(f"{url}: {str(exc)[:180]}")
    raise RuntimeError("All public BSE master mirrors failed: " + " | ".join(failures))


def _fetch_bse_fyers_master():
    """Load BSE cash equities from the public FYERS symbol-master JSON."""
    response = requests.get(BSE_FYERS_JSON_URL, headers={"User-Agent": "Mozilla/5.0"}, timeout=45)
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict) or len(payload) < 1000:
        raise ValueError(f"FYERS BSE master returned unexpected payload ({len(payload) if hasattr(payload, '__len__') else 'unknown'} records)")
    rows = []
    for ticker, item in payload.items():
        if not isinstance(item, dict):
            continue
        exch = str(item.get("exchangeName", item.get("exchange", ""))).upper()
        series = str(item.get("exSeries", "")).upper()
        sym = str(item.get("exSymbol", item.get("exSymName", ""))).strip()
        name = str(item.get("symDetails", item.get("symbolDesc", ""))).strip()
        isin = str(item.get("isin", "")).strip()
        if exch not in ("BSE", "12") and not str(ticker).upper().startswith("BSE:"):
            continue
        if series and series not in ("A", "B", "T", "X", "XT", "Z", "EQ"):
            continue
        if not sym:
            sym = str(ticker).split(":")[-1].split("-")[0]
        if sym and name:
            rows.append({"symbol": sym, "name": name, "isin": isin, "exchange": "BSE", "series": series or "EQ"})
    out = pd.DataFrame(rows)
    if len(out) < 1000:
        raise ValueError(f"FYERS BSE master yielded only {len(out)} cash-equity rows")
    out = out.drop_duplicates(["exchange", "symbol"]).reset_index(drop=True)
    out.attrs["source_warning"] = f"BSE universe loaded from FYERS public symbol master ({len(out)} rows)."
    return out

def _is_descriptive_company_name(value, symbol=""):
    name = str(value or "").strip()
    if not name or name.lower() in ("nan", "none", "null", "<na>"):
        return False
    compact = name.replace(",", "").replace(".", "", 1).strip()
    if compact.isdigit():
        return False
    return _normalise_bse_key(name) != _normalise_bse_key(symbol)


def _normalise_bse_key(value):
    code = str(value or "").strip().upper().replace(",", "")
    if code.endswith(".0") and code[:-2].isdigit():
        code = code[:-2]
    return code


def _enrich_bse_names_with_fyers(bse_frame, fyers_frame=None):
    """Resolve BSE numeric scrip codes to descriptive FYERS names via ISIN/ticker."""
    if bse_frame is None or bse_frame.empty:
        return bse_frame
    result = bse_frame.copy()
    if "name" not in result.columns:
        result["name"] = ""
    if fyers_frame is None:
        try:
            fyers_frame = _fetch_bse_fyers_master()
        except Exception:
            return result
    if fyers_frame is None or fyers_frame.empty:
        return result

    fyers_by_isin, fyers_by_symbol = {}, {}
    for row in fyers_frame.to_dict("records"):
        symbol = _normalise_bse_key(row.get("symbol", ""))
        isin = str(row.get("isin", "") or "").strip().upper()
        name = str(row.get("name", "") or "").strip()
        if not _is_descriptive_company_name(name, symbol):
            continue
        if isin:
            fyers_by_isin[isin] = name
        if symbol:
            fyers_by_symbol[symbol] = name

    for index, row in result.iterrows():
        symbol = _normalise_bse_key(row.get("symbol", ""))
        current = str(row.get("name", "") or "").strip()
        if _is_descriptive_company_name(current, symbol):
            # Keep BSE's security-level SCRIP_NAME. If that field is a ticker,
            # replace it with FYERS' descriptive security name when available.
            ticker_match = fyers_by_symbol.get(_normalise_bse_key(current))
            if ticker_match and ticker_match != current:
                result.at[index, "name"] = ticker_match
            continue

        # Use ISIN only when BSE supplied no usable security name. Some FYERS
        # rows expose the AMC/issuer rather than the listed ETF's full name.
        isin = str(row.get("isin", "") or "").strip().upper()
        resolved = fyers_by_isin.get(isin) if isin else None
        if not resolved:
            resolved = fyers_by_symbol.get(_normalise_bse_key(current)) if current else None
        if resolved:
            result.at[index, "name"] = resolved
    return result


def fetch_bse_universe():
    """Prefer BSE beta API, then public masters, then legacy API; enrich issuer names."""
    failures = []
    for loader in (_fetch_bse_beta, _fetch_bse_master_fallback, _fetch_bse_fyers_master):
        try:
            data = loader()
            if loader is not _fetch_bse_fyers_master:
                data = _enrich_bse_names_with_fyers(data)
            return data
        except Exception as exc:
            failures.append(f"{loader.__name__}: {str(exc)[:220]}")
    try:
        response = requests.get(
            BSE_API_URL, headers=BSE_HEADERS,
            params={"Group": "", "Scripcode": "", "industry": "", "segment": "Equity", "status": "Active"},
            timeout=30,
        )
        response.raise_for_status()
        data = _parse_bse_api_payload(response.json())
        data = _enrich_bse_names_with_fyers(data)
        data.attrs["source_warning"] = "BSE beta and mirrors unavailable; loaded from legacy API."
        return data
    except Exception as exc:
        failures.append(f"legacy API: {str(exc)[:220]}")
        raise RuntimeError("All BSE sources failed: " + " | ".join(failures)) from exc

def load_full_universe():
    """Load both NSE and BSE; never report a partial exchange list as complete."""
    loaders = (fetch_nse_universe, fetch_bse_universe)
    results, errors = [], []
    for loader in loaders:
        try:
            loaded = loader()
            if loaded is None or loaded.empty:
                raise ValueError("exchange loader returned zero securities")
            results.append(loaded)
            source_warning = loaded.attrs.get("source_warning")
            if source_warning:
                errors.append(source_warning)
        except Exception as exc:
            errors.append(f"{loader.__name__}: {exc}")

    if len(results) != len(loaders):
        raise RuntimeError(
            "Incomplete NSE+BSE universe; refusing to scan a partial list. "
            + " | ".join(errors)
        )

    universe = pd.concat(results, ignore_index=True)
    universe["isin"] = universe["isin"].replace({"nan": "", "None": ""}).fillna("").str.strip()
    universe["symbol"] = universe["symbol"].astype(str).str.strip()
    universe["name"] = universe["name"].astype(str).str.strip()
    universe = universe.drop_duplicates(["exchange", "symbol"]).reset_index(drop=True)

    loaded_exchanges = set(universe["exchange"].astype(str).str.upper().unique())
    missing_exchanges = {"NSE", "BSE"} - loaded_exchanges
    if missing_exchanges:
        raise RuntimeError(
            "Incomplete exchange universe; missing "
            + ", ".join(sorted(missing_exchanges))
            + ". Refusing to scan a partial list."
        )
    return universe, errors
