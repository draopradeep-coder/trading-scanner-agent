"""Shared daily scanner candidate loader with conservative quality filters."""
from datetime import datetime, date, timedelta
import time
from zoneinfo import ZoneInfo
import pandas as pd
from scanner_engine import load_progress
import json
import requests
import streamlit as st
from universe import fetch_nse_universe, fetch_bse_universe, _fetch_bse_fyers_master


def _normalize_security_code(value):
    """Normalize NSE tickers and BSE numeric scrip codes to a stable key."""
    code = str(value).strip().upper().replace(",", "")
    if code.endswith(".0") and code[:-2].isdigit():
        code = code[:-2]
    return code.removesuffix(".NS").removesuffix(".BO").removesuffix(".NSE").removesuffix(".BSE")


@st.cache_data(ttl=86400, show_spinner=False)
def _company_name_map():
    """Build an exchange-qualified lookup from the NSE/BSE security master."""
    # Resolve both exchanges from their official security masters. Earlier
    # versions populated only BSE, leaving NSE tickers displayed as unavailable.
    names = {}
    try:
        nse = fetch_nse_universe()
        for row in nse.to_dict("records"):
            symbol = _normalize_security_code(row.get("symbol", ""))
            name = str(row.get("name", "")).strip()
            if symbol and name and name.lower() not in ("nan", "none", "null") and not name.isdigit() and _normalize_security_code(name) != symbol:
                names[("NSE", symbol)] = name
    except Exception:
        pass

    # Load BSE independently; an outage must not discard already-resolved NSE names.
    try:
        bse = fetch_bse_universe()
    except Exception:
        return names
    for row in bse.to_dict("records"):
        symbol = _normalize_security_code(row.get("symbol", ""))
        name = str(row.get("name", "")).strip()
        if not symbol or not name or name.lower() in ("nan", "none", "null"):
            continue
        # Reject numeric labels and symbol/code echoes, never call those a name.
        if name.replace(".", "", 1).isdigit() or _normalize_security_code(name) == symbol:
            continue
        names[("BSE", symbol)] = name

    # BSE rows are keyed by numeric scrip code, while descriptive masters may
    # be keyed by ticker. Enrich the BSE universe through ISIN/ticker crosswalks
    # before creating the code -> company-name lookup.
    try:
        from universe import _enrich_bse_names_with_fyers
        bse = _enrich_bse_names_with_fyers(bse, _fetch_bse_fyers_master())
        for row in bse.to_dict("records"):
            symbol = _normalize_security_code(row.get("symbol", ""))
            name = str(row.get("name", "")).strip()
            if (symbol and name and not name.replace(",", "").replace(".", "", 1).isdigit()
                    and _normalize_security_code(name) != symbol):
                names[("BSE", symbol)] = name
    except Exception:
        pass
    return names


def _attach_company_names(frame):
    """Attach security-master names to both new and previously saved scan rows."""
    result = frame.copy()
    if result.empty:
        result["company_name"] = pd.Series(dtype="object")
        return result

    # Prefer the name captured with the scan itself, then fill older checkpoints
    # from the current exchange security master.
    existing = result.get("company_name", pd.Series("", index=result.index)).fillna("").astype(str).str.strip()
    names = {}
    try:
        names = _company_name_map()
    except Exception:
        # Keep the scan usable if the exchange master is temporarily unavailable;
        # the unresolved label below makes the missing mapping explicit.
        pass

    def resolve(row):
        saved_name = str(existing.loc[row.name]).strip()
        if saved_name and not saved_name.isdigit() and saved_name.lower() not in ("nan", "none", "null"):
            return saved_name
        exchange = str(row.get("exchange", "")).strip().upper()
        code = _normalize_security_code(row.get("symbol", ""))
        return names.get((exchange, code), f"Name unavailable ({code})")

    result["company_name"] = result.apply(resolve, axis=1)
    return result

REMOTE_STATE_URL = "https://raw.githubusercontent.com/draopradeep-coder/trading-scanner-agent/scanner-state/scanner_progress.json"
OFFICIAL_SOURCE = "NSE+BSE official UDiFF bhavcopy"


def _as_date(value):
    if value is None:
        return None
    raw = str(value).strip()
    if not raw:
        return None
    if raw.lstrip("+-").isdigit():
        number = int(raw)
        digits = len(raw.lstrip("+-"))
        unit = "ns" if digits >= 18 else "us" if digits >= 15 else "ms" if digits >= 12 else None
        if unit is None:
            return None
        parsed = pd.to_datetime(number, unit=unit, errors="coerce")
        return None if pd.isna(parsed) else parsed.date()
    try:
        return date.fromisoformat(raw[:10])
    except (TypeError, ValueError):
        parsed = pd.to_datetime(raw, errors="coerce")
        return None if pd.isna(parsed) else parsed.date()


def _load_verified_checkpoint():
    """Prefer the newest verified remote snapshot; retain the full checkpoint as fallback."""
    progress = load_progress()
    compact = None
    try:
        compact_url = REMOTE_STATE_URL.replace("scanner_progress.json", "scanner_snapshot.json")
        response = requests.get(compact_url, headers={"Cache-Control": "no-cache", "Pragma": "no-cache"}, params={"refresh": str(time.time_ns())}, timeout=(5, 30))
        response.raise_for_status()
        remote = response.json()
        rows = remote.get("records") if isinstance(remote, dict) else None
        if (
            isinstance(remote, dict)
            and remote.get("data_source") == OFFICIAL_SOURCE
            and isinstance(rows, list)
            and remote.get("scan_date")
        ):
            compact = dict(remote)
            compact["records"] = {
                f"{item.get('exchange', '')}:{item.get('symbol', '')}": item
                for item in rows if isinstance(item, dict)
            }
            compact["snapshot_only"] = True
    except (requests.RequestException, ValueError, TypeError):
        pass

    if compact:
        if not (progress and isinstance(progress.get("records"), dict)
                and progress.get("data_source") == OFFICIAL_SOURCE):
            return compact
        progress_date = _as_date(progress.get("scan_date"))
        compact_date = _as_date(compact.get("scan_date"))
        if compact_date and (not progress_date or compact_date > progress_date):
            return compact
        if compact_date == progress_date:
            if str(compact.get("updated", "")) > str(progress.get("updated", "")):
                return compact
        return progress

    if progress and isinstance(progress.get("records"), dict) and progress.get("data_source") == OFFICIAL_SOURCE:
        return progress
    try:
        response = requests.get(REMOTE_STATE_URL, timeout=(10, 60))
        response.raise_for_status()
        remote = response.json()
        if isinstance(remote, dict) and isinstance(remote.get("records"), dict) and remote.get("data_source") == OFFICIAL_SOURCE:
            return remote
    except (requests.RequestException, ValueError, TypeError):
        pass
    return progress


def _is_latest_completed_session(scan_date, today):
    """Allow Friday's close for the weekend and Monday pre-market, but not stale weekday data."""
    scanned = _as_date(scan_date)
    if not scanned:
        return False
    if scanned == today:
        return True
    if today.weekday() == 5:  # Saturday: Friday is the latest regular session.
        return scanned == today - timedelta(days=1)
    if today.weekday() == 6:  # Sunday: Friday remains the latest regular session.
        return scanned == today - timedelta(days=2)
    if today.weekday() == 0:  # Monday pre-market: Friday is the latest regular session.
        return scanned == today - timedelta(days=3)
    return scanned == today - timedelta(days=1)


def load_trade_plan_candidates(limit=200, min_score=40, min_rr=1.5, max_rsi=75):
    progress = _load_verified_checkpoint()
    if not progress or not progress.get("records"):
        return None, None, "No verified official exchange scanner snapshot is available yet."
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    scan_date = progress.get("scan_date")
    if not _is_latest_completed_session(scan_date, today):
        return progress, None, (
            f"Latest saved scan is {scan_date or 'unknown'}; it is not the latest completed "
            f"trading session for {today.isoformat()}. Refresh the official scanner data."
        )
    rows = [
        rec.get("result") for rec in progress["records"].values()
        if isinstance(rec, dict) and rec.get("status") == "analyzed"
        and isinstance(rec.get("result"), dict)
    ]
    if not rows:
        return progress, None, "No successful analysis records are available yet."
    df = pd.DataFrame(rows)
    latest_session = _as_date(scan_date)
    if latest_session:
        # Never present an old or undated per-stock close as if it belongs to
        # the latest exchange session. Legacy checkpoints may encode dates as epoch-us.
        raw_dates = df["data_date"] if "data_date" in df.columns else pd.Series(None, index=df.index)
        row_dates = raw_dates.map(_as_date)
        df = df[row_dates.ge(latest_session)].copy()
        if df.empty:
            return progress, None, (
                f"The checkpoint says {scan_date}, but its saved stock prices are older. "
                "Those stale rows are being withheld until the official scanner republishes current-session data."
            )
    # Classify market breadth from all current-session analysed stocks,
    # before score, entry, RR and RSI filters narrow the candidate list.
    breadth_changes = pd.to_numeric(
        df.get("change_pct", pd.Series(0, index=df.index)), errors="coerce"
    ).dropna()
    breadth_advancing = int((breadth_changes > 0).sum())
    breadth_declining = int((breadth_changes < 0).sum())
    universe_median_change = float(breadth_changes.median()) if not breadth_changes.empty else 0.0
    breadth_ratio = breadth_advancing / breadth_declining if breadth_declining else None
    breadth_class = (("Positive" if breadth_ratio >= 1.5 else
                      "Negative" if breadth_ratio <= 0.67 else "Mixed")
                     if breadth_ratio is not None else "—")

    required = ["symbol", "exchange", "price", "entry", "stop_loss", "target1", "target2", "target3", "score"]
    missing = [c for c in required if c not in df.columns]
    if missing:
        return progress, None, "Missing saved fields: " + ", ".join(missing)
    df = df.dropna(subset=["price", "entry", "stop_loss", "target1", "target2", "target3", "score"]).copy()
    df = df[(df.entry > df.stop_loss) & (df.target1 > df.entry) & (df.score >= min_score)].copy()
    if df.empty:
        return progress, None, f"No valid setups with score >= {min_score}."
    # Enrich the raw checkpoint rows so the Streamlit pages and API-facing
    # candidate loader use the same explainable research methodology.
    from trading_intelligence import enrich_research
    def _research_number(value, default=0.0):
        try:
            number = float(value)
            return number if pd.notna(number) else default
        except (TypeError, ValueError):
            return default

    research_input = []
    for _, item in df.iterrows():
        entry_value = _research_number(item.get("entry"))
        stop_value = _research_number(item.get("stop_loss"))
        target_value = _research_number(item.get("target1"))
        risk_reward = (target_value - entry_value) / (entry_value - stop_value) if entry_value > stop_value else 0
        research_input.append({
            "Trend": "UP" if bool(item.get("trend_up", False)) else "NOT CONFIRMED",
            "Breakout": bool(item.get("breakout20", False)),
            "Volume ratio": _research_number(item.get("volume_ratio")),
            "RSI": _research_number(item.get("rsi14"), 50),
            "Risk/reward": risk_reward,
            "Price": _research_number(item.get("price")),
            "_SMA20": _research_number(item.get("sma20")),
            "Change %": _research_number(item.get("change_pct")),
        })
    enriched = enrich_research(research_input, breadth_class, universe_median_change=universe_median_change)
    df["research_score"] = [x["Research score"] for x in enriched]
    df["research_stars"] = [x["Research stars"] for x in enriched]
    df["market_regime"] = [x["Market regime"] for x in enriched]
    df["relative_strength"] = [x["Relative strength vs universe"] for x in enriched]
    df["entry_research"] = [x["Entry research"] for x in enriched]
    df["research_flags"] = [x["Research flags"] for x in enriched]
    risk = df.entry - df.stop_loss
    for n in (1, 2, 3):
        df[f"rr_t{n}"] = (df[f"target{n}"] - df.entry) / risk
    df["rsi14"] = pd.to_numeric(df.get("rsi14", pd.Series(index=df.index, dtype=float)), errors="coerce")
    df = df[df.rr_t2 >= min_rr].copy()
    if "rsi14" in df.columns:
        df = df[df.rsi14.isna() | (df.rsi14 <= max_rsi)].copy()
    if df.empty:
        return progress, None, f"No setups pass minimum {min_rr:.1f}R target-2 and RSI <= {max_rsi} (missing RSI retained)."
    df["stars"] = df.score.apply(lambda s: "★★★★★" if s >= 85 else "★★★★☆" if s >= 70 else "★★★☆☆" if s >= 55 else "★★☆☆☆")
    sort_cols = [c for c in ["score", "breakout20", "volume_ratio", "trend_up"] if c in df.columns]
    if sort_cols:
        df = df.sort_values(sort_cols, ascending=[False] * len(sort_cols))
    return progress, _attach_company_names(df.head(max(1, int(limit)))), None
