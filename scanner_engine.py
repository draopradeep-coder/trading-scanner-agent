
"""Daily technical scanner for NSE/BSE cash equities; resumable local progress."""
import json, os, time, hashlib
import requests
from datetime import datetime
from zoneinfo import ZoneInfo
from concurrent.futures import ThreadPoolExecutor, as_completed
import pandas as pd
import numpy as np

STATE_FILE = "scanner_progress.json"
LEGACY_BACKUP_FILE = "scanner_progress_yahoo_legacy_backup.json"
REMOTE_CLEAR_MARKER = "scanner_progress.remote_cleared"
REMOTE_STATE_URL = "https://raw.githubusercontent.com/draopradeep-coder/trading-scanner-agent/scanner-state/scanner_progress.json"
DATA_SOURCE_ID = "NSE+BSE official UDiFF bhavcopy"
_MARKET_HISTORY_CACHE = None
_REMOTE_PROGRESS_CACHE = {"expires": 0.0, "payload": None}


def _load_remote_progress():
    """Read the durable GitHub Actions checkpoint when running on ephemeral Cloud storage."""
    global _REMOTE_PROGRESS_CACHE
    now = time.monotonic()
    if now < _REMOTE_PROGRESS_CACHE["expires"]:
        payload = _REMOTE_PROGRESS_CACHE["payload"]
        return json.loads(payload) if payload else None

    payload_text = None
    try:
        response = requests.get(
            REMOTE_STATE_URL,
            headers={"Cache-Control": "no-cache", "Pragma": "no-cache"},
            params={"refresh": str(int(now))},
            timeout=(3, 8),
        )
        if response.status_code == 404:
            response.raise_for_status()
        response.raise_for_status()
        payload = response.json()
        if (
            not isinstance(payload, dict)
            or not isinstance(payload.get("records"), dict)
            or payload.get("data_source") != DATA_SOURCE_ID
        ):
            raise ValueError("Remote scanner checkpoint is not a verified official-source snapshot.")
        payload_text = json.dumps(payload, ensure_ascii=False)
    except (requests.RequestException, ValueError, TypeError):
        payload_text = None

    _REMOTE_PROGRESS_CACHE = {"expires": now + 30.0, "payload": payload_text}
    return json.loads(payload_text) if payload_text else None


def _get_official_market_history():
    global _MARKET_HISTORY_CACHE
    if _MARKET_HISTORY_CACHE is None:
        from exchange_bhavcopy import load_exchange_history
        _MARKET_HISTORY_CACHE = load_exchange_history()
    return _MARKET_HISTORY_CACHE


def _rsi(close, period=14):
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(period).mean()
    loss = -delta.clip(upper=0).rolling(period).mean()
    rs = gain / loss.replace(0, np.nan)
    rsi = 100 - (100 / (1 + rs))
    rsi = rsi.mask((loss == 0) & (gain > 0), 100)
    rsi = rsi.mask((loss == 0) & (gain == 0), 50)
    return rsi


def _tier(score):
    if score >= 85:
        return "A+"
    if score >= 70:
        return "A"
    if score >= 55:
        return "B"
    return "C"


def _scan_one_status(row, market_history):
    symbol = str(row.get("symbol", "")).strip().upper()
    exchange = str(row.get("exchange", "")).upper()
    symbol = symbol.removesuffix(".NS").removesuffix(".BO")

    if symbol in ("", "NAN", "NONE", "NULL", "<NA>"):
        return {"status": "failed", "reason": "Invalid symbol"}
    if exchange not in ("NSE", "BSE"):
        return {"status": "failed", "reason": "Invalid exchange"}

    df = market_history.get(f"{exchange}:{symbol}")
    if df is None or df.empty:
        return {"status": "failed", "reason": "No matching security rows in official NSE/BSE UDiFF bhavcopy history"}

    try:
        required = ("Close", "High", "Low", "Volume")
        missing = [field for field in required if field not in df.columns]
        if missing:
            return {"status": "failed", "reason": "Official bhavcopy missing OHLCV fields: " + ", ".join(missing)}

        selected = (["Date"] if "Date" in df.columns else []) + ["Open", "High", "Low", "Close", "Volume"]
        clean = df.loc[:, selected].copy()
        if "Date" in clean.columns:
            clean["Date"] = pd.to_datetime(clean["Date"], errors="coerce")
        for field in clean.columns:
            if field != "Date":
                clean[field] = pd.to_numeric(clean[field], errors="coerce")
        clean = clean.replace([np.inf, -np.inf], np.nan).dropna(subset=list(clean.columns))
        clean = clean[
            (clean["Close"] > 0) & (clean["High"] > 0)
            & (clean["Low"] > 0) & (clean["Volume"] >= 0)
        ]
        if "Date" in clean.columns:
            clean = clean.sort_values("Date")
        if len(clean) < 50:
            return {"status": "failed", "reason": f"Insufficient official daily history: {len(clean)} valid sessions; 50 required"}

        close, high, low, volume = [clean[col].astype(float) for col in ("Close", "High", "Low", "Volume")]
        price = float(close.iloc[-1])
        sma20 = float(close.rolling(20).mean().iloc[-1])
        sma50 = float(close.rolling(50).mean().iloc[-1])
        rsi = float(_rsi(close).iloc[-1])
        if not np.isfinite(rsi):
            rsi = 50.0

        tr = pd.concat([
            high - low,
            (high - close.shift()).abs(),
            (low - close.shift()).abs()
        ], axis=1).max(axis=1)
        atr = float(tr.rolling(14, min_periods=1).mean().iloc[-1])
        avgvol = float(volume.rolling(20, min_periods=1).mean().iloc[-1])
        if not all(np.isfinite(x) and x > 0 for x in (price, sma20, sma50)):
            return {"status": "failed", "reason": "Invalid price or moving-average values in official bhavcopy"}
        atr_fallback = not np.isfinite(atr) or atr <= 0
        if atr_fallback:
            atr = max(price * 0.01, 0.05)

        volratio = float(volume.iloc[-1] / avgvol) if avgvol and np.isfinite(avgvol) else 0.0
        if not np.isfinite(volratio):
            volratio = 0.0
        prior_high = float(high.iloc[-21:-1].max())
        breakout = price > prior_high
        trend = price > sma20 > sma50
        score = int(
            (25 if price > sma20 else 0)
            + (25 if sma20 > sma50 else 0)
            + (20 if breakout else 0)
            + (15 if volratio >= 1.5 else 0)
            + (15 if 50 <= rsi <= 70 else 0)
        )

        entry = price
        stop = entry - 1.5 * atr
        risk = entry - stop
        extension_pct = (price / sma20 - 1) * 100 if sma20 > 0 else 0.0
        atr_above_sma20 = (price - sma20) / atr if atr > 0 else 0.0
        risk_pct = risk / entry * 100 if entry > 0 else 0.0
        quality_warnings = []
        if atr_fallback:
            quality_warnings.append("ATR fallback used: flat/zero recent trading range")
        if extension_pct > 8:
            quality_warnings.append("Price extended >8% above SMA20")
        if atr_above_sma20 > 2:
            quality_warnings.append("Price more than 2 ATR above SMA20")
        if rsi >= 70:
            quality_warnings.append("RSI overbought (warning only)")
        if risk_pct > 8:
            quality_warnings.append("Stop distance exceeds 8% of entry")
        if not breakout:
            quality_warnings.append("Awaiting close above prior 20-session high for breakout confirmation")

        previous_close = float(close.iloc[-2])
        change_pct = (price / previous_close - 1) * 100 if previous_close > 0 else 0.0

        result = {
            "symbol": symbol, "exchange": exchange, "company_name": str(row.get("name", "")).strip(), "ticker": f"{exchange}:{symbol}",
            "price": round(price, 2), "previous_close": round(previous_close, 2),
            "change_pct": round(change_pct, 2), "rsi14": round(rsi, 1), "atr14": round(atr, 2),
            "volume_ratio": round(volratio, 2), "sma20": round(sma20, 2),
            "sma50": round(sma50, 2), "breakout20": bool(breakout), "trend_up": bool(trend),
            "score": score, "tier": _tier(score), "entry": round(entry, 2),
            "stop_loss": round(stop, 2), "target1": round(entry + risk, 2),
            "target2": round(entry + 2 * risk, 2), "target3": round(entry + 3 * risk, 2),
            "setup": "Swing / momentum (official exchange daily data)",
            "data_source": DATA_SOURCE_ID,
            "data_date": clean["Date"].max().strftime("%Y-%m-%d") if "Date" in clean.columns else "",
            "quality_warnings": quality_warnings, "extension_pct": round(extension_pct, 2),
            "atr_above_sma20": round(atr_above_sma20, 2), "risk_pct": round(risk_pct, 2)
        }
        return {"status": "analyzed", "result": result, "candidate": score >= 40}
    except Exception as exc:
        return {"status": "failed", "reason": str(exc)[:180]}

def load_progress(include_legacy=False):
    local_state = None
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as handle:
            candidate = json.load(handle)
        if include_legacy or candidate.get("data_source") == DATA_SOURCE_ID:
            local_state = candidate
    except (OSError, ValueError, TypeError):
        pass

    # Cloud pages may create an empty local state before the background worker
    # publishes its durable checkpoint. Always compare both copies so an empty
    # or older ephemeral file cannot hide a newer GitHub scanner snapshot.
    remote_state = _load_remote_progress()
    # Suppress only checkpoints that predate an explicit reset. Old marker files
    # containing the legacy word "cleared" must not block Cloud forever.
    cleared_at = ""
    try:
        with open(REMOTE_CLEAR_MARKER, "r", encoding="utf-8") as marker:
            cleared_at = marker.read().strip()
    except OSError:
        pass
    if remote_state and remote_state.get("data_source") == DATA_SOURCE_ID:
        remote_updated = str(remote_state.get("updated", ""))
        if cleared_at and cleared_at != "cleared" and remote_updated <= cleared_at:
            remote_state = None
    if remote_state and remote_state.get("data_source") == DATA_SOURCE_ID:
        if local_state is None:
            return remote_state
        local_key = (
            str(local_state.get("scan_date", "")),
            str(local_state.get("updated", "")),
            len(local_state.get("records", {})),
        )
        remote_key = (
            str(remote_state.get("scan_date", "")),
            str(remote_state.get("updated", "")),
            len(remote_state.get("records", {})),
        )
        if remote_key > local_key:
            return remote_state

    return local_state


def clear_progress():
    try:
        os.remove(STATE_FILE)
    except FileNotFoundError:
        pass
    # Hide checkpoints that existed at reset time, but allow later fresh scans.
    with open(REMOTE_CLEAR_MARKER, "w", encoding="utf-8") as marker:
        marker.write(datetime.now(ZoneInfo("Asia/Kolkata")).isoformat())


def refresh_remote_progress_cache():
    """Force the next dashboard read to fetch the newest published checkpoint."""
    global _REMOTE_PROGRESS_CACHE
    _REMOTE_PROGRESS_CACHE = {"expires": 0.0, "payload": None}


def _saved_data_date(value):
    """Parse ISO dates and legacy pandas epoch timestamps saved in old checkpoints."""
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
    else:
        parsed = pd.to_datetime(raw, errors="coerce")
    return None if pd.isna(parsed) else parsed.date()


def _canonical_key(row):
    exchange = str(row.get("exchange", "")).strip().upper()
    symbol = str(row.get("symbol", "")).strip().upper()
    symbol = symbol.removesuffix(".NS").removesuffix(".BO")
    return f"{exchange}:{symbol}"


def scan_batch(universe, batch_size=200, retry_failed=False, workers=2, market_history=None):
    # Normalize and deduplicate the input before fingerprinting or scheduling.
    rows = universe.to_dict("records")
    unique_rows = {}
    for row in rows:
        key = _canonical_key(row)
        if key not in unique_rows:
            row = dict(row)
            row["symbol"] = str(row.get("symbol", "")).strip().upper().removesuffix(".NS").removesuffix(".BO")
            row["exchange"] = str(row.get("exchange", "")).strip().upper()
            unique_rows[key] = row
    rows = list(unique_rows.values())
    keys = [_canonical_key(row) for row in rows]
    fingerprint = hashlib.sha256((DATA_SOURCE_ID + "\n" + "\n".join(keys)).encode()).hexdigest()

    # Load the official exchange archives before deciding whether saved results
    # are reusable. A new bhavcopy session invalidates the previous session's
    # technical results; weekends/holidays do not, because the data date stays
    # unchanged.
    if market_history is None:
        market_history = _get_official_market_history()
    latest_by_exchange = {}
    for history_key, frame in market_history.items():
        if not isinstance(frame, pd.DataFrame) or frame.empty or "Date" not in frame.columns:
            continue
        exchange = str(history_key).partition(":")[0].upper()
        if exchange not in ("NSE", "BSE"):
            continue
        latest = pd.to_datetime(frame["Date"], errors="coerce").max()
        if pd.notna(latest):
            latest_by_exchange[exchange] = max(
                latest_by_exchange.get(exchange, latest.date()), latest.date()
            )
    if set(latest_by_exchange) != {"NSE", "BSE"}:
        raise RuntimeError(
            "Cannot auto-refresh without verified latest trading dates from both NSE and BSE."
        )
    latest_session = min(latest_by_exchange.values()).isoformat()

    state = load_progress(include_legacy=True) or {}
    # The first scan after an explicit reset starts a new local checkpoint.
    try:
        os.remove(REMOTE_CLEAR_MARKER)
    except FileNotFoundError:
        pass
    scan_date = latest_session

    # Keep legacy Yahoo results as an audit backup, but never count them as
    # official exchange-data coverage.
    source_changed = bool(state.get("records")) and state.get("data_source") != DATA_SOURCE_ID
    if source_changed and not os.path.exists(LEGACY_BACKUP_FILE):
        try:
            with open(LEGACY_BACKUP_FILE, "w", encoding="utf-8") as handle:
                json.dump(state, handle, ensure_ascii=False)
        except OSError:
            pass

    # Retain the checkpoint between reruns, weekends and exchange holidays.
    # Rebuild it only when the actual official market session advances or the
    # loaded NSE/BSE universe changes.
    prior_market_date = str(state.get("market_data_date") or state.get("scan_date") or "")
    universe_changed = state.get("universe_fingerprint") != fingerprint
    source_changed = state.get("data_source") != DATA_SOURCE_ID
    session_changed = prior_market_date != latest_session
    if universe_changed or source_changed or session_changed:
        # Keep a compact comparison of the previous session's strongest valid
        # candidates before resetting the daily technical results. This lets
        # the UI show which ideas are genuinely new versus still qualifying.
        previous_session = None
        if session_changed and not universe_changed and not source_changed:
            previous_rows = []
            for record in state.get("records", {}).values():
                if not isinstance(record, dict) or record.get("status") != "analyzed" or not record.get("candidate"):
                    continue
                result = record.get("result")
                if not isinstance(result, dict):
                    continue
                previous_rows.append({
                    "exchange": str(result.get("exchange") or record.get("exchange") or "").upper(),
                    "symbol": str(result.get("symbol") or record.get("symbol") or "").upper(),
                    "company_name": str(result.get("company_name") or record.get("company_name") or ""),
                    "score": int(result.get("score") or 0),
                    "price": result.get("price"),
                })
            previous_rows.sort(key=lambda item: item["score"], reverse=True)
            previous_session = {
                "scan_date": prior_market_date,
                "candidates": previous_rows[:500],
            }
        state = {
            "records": {},
            "universe_total": len(rows),
            "universe_fingerprint": fingerprint,
            "data_source": DATA_SOURCE_ID,
            "scan_date": scan_date,
            "market_data_date": latest_session,
            "scan_started_at": datetime.now(ZoneInfo("Asia/Kolkata")).isoformat(),
            "previous_session": previous_session,
        }

    records = state.get("records", {})
    state["universe_total"] = len(rows)
    state["universe_fingerprint"] = fingerprint
    state["scan_date"] = latest_session
    state["market_data_date"] = latest_session
    state.setdefault("scan_started_at", datetime.now(ZoneInfo("Asia/Kolkata")).isoformat())
    pending = []
    failed_retry_queue = []

    for i, row in enumerate(rows):
        key = _canonical_key(row)
        existing = records.get(key)

        if existing and existing.get("status") == "analyzed":
            # A prior "analyzed" flag is not proof that its price is current.
            # Compare the saved row date with this security's newest official
            # bhavcopy row; stale legacy records must be recalculated.
            history_frame = market_history.get(key)
            if isinstance(history_frame, pd.DataFrame) and not history_frame.empty and "Date" in history_frame:
                latest_security_date = pd.to_datetime(
                    history_frame["Date"], errors="coerce"
                ).max()
                saved_result = existing.get("result") if isinstance(existing.get("result"), dict) else {}
                saved_date = _saved_data_date(saved_result.get("data_date"))
                # A security is reusable only when its saved close is from
                # the latest shared NSE+BSE session AND matches its own latest
                # official row. A thinly traded stock's older last trade is not
                # a current-session price and must never remain a recommendation.
                if (
                    pd.notna(latest_security_date)
                    and saved_date is not None
                    and saved_date == latest_security_date.date()
                    and saved_date.isoformat() == latest_session
                ):
                    continue
                # Missing, older, or inconsistent dates are recalculated below.
            # If official history is missing, let _scan_one_status record a
            # failure rather than retaining an old analyzed/candidate record.
        if existing and existing.get("status") == "failed":
            if not retry_failed:
                continue
            failed_retry_queue.append((int(existing.get("retry_count", 0)), i, key, row))
            continue

        pending.append((i, key, row))

    # Retry mode exclusively selects failed rows; normal mode selects unscanned rows.
    if retry_failed:
        failed_retry_queue.sort(key=lambda item: (item[0], item[1]))
        pending = [(i, key, row) for _, i, key, row in failed_retry_queue]

    pending = pending[:max(1, int(batch_size))]

    # Exchange-wide official history is already loaded once above; worker
    # threads only calculate indicators locally, never request prices per stock.
    completed_since_checkpoint = 0

    def checkpoint():
        state["records"] = records
        state["updated"] = pd.Timestamp.now().isoformat()
        # Atomic save after each completed symbol so larger batches still
        # preserve progress if a request times out or the app reruns.
        tmp = f"{STATE_FILE}.{os.getpid()}.{time.time_ns()}.tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(state, f, ensure_ascii=False)
            os.replace(tmp, STATE_FILE)
        finally:
            try:
                if os.path.exists(tmp):
                    os.remove(tmp)
            except OSError:
                pass

    with ThreadPoolExecutor(max_workers=max(1, min(int(workers), 4))) as pool:
        futures = {pool.submit(_scan_one_status, row, market_history): (i, key, row) for i, key, row in pending}
        for future in as_completed(futures):
            i, key, row = futures[future]
            try:
                outcome = future.result()
            except Exception as exc:
                outcome = {"status": "failed", "reason": str(exc)[:180]}
            # Only a stock with an official close on the latest shared
            # exchange session can qualify as a fresh recommendation. Keep
            # older-history rows for audit/coverage, but never surface them.
            result = outcome.get("result") if isinstance(outcome.get("result"), dict) else None
            candidate = bool(outcome.get("candidate", False))
            reason = outcome.get("reason", "")
            if outcome.get("status") == "analyzed" and result is not None:
                result_date = _saved_data_date(result.get("data_date"))
                if result_date is None or result_date.isoformat() != latest_session:
                    candidate = False
                    result["freshness_status"] = "stale"
                    warning = (
                        f"Excluded from recommendations: latest official close is "
                        f"{result_date.isoformat() if result_date else 'undated'}, "
                        f"not the latest shared NSE/BSE session {latest_session}."
                    )
                    warnings = result.setdefault("quality_warnings", [])
                    if warning not in warnings:
                        warnings.append(warning)
                    reason = warning
                else:
                    result["freshness_status"] = "current"
            previous = records.get(key, {})
            records[key] = {
                "symbol": str(row.get("symbol", "")),
                "exchange": str(row.get("exchange", "")),
                "company_name": str(row.get("name", "")).strip(),
                "retry_count": int(previous.get("retry_count", 0)) + (1 if previous.get("status") == "failed" else 0),
                "status": outcome["status"],
                "reason": reason,
                "candidate": candidate,
                "result": result
            }
            completed_since_checkpoint += 1
            # Batch atomic writes to avoid rewriting the entire growing checkpoint
            # thousands of times during a full-universe run. At most 24 completed
            # outcomes may need to be retried after an unexpected process stop.
            if completed_since_checkpoint >= 25:
                checkpoint()
                completed_since_checkpoint = 0

    checkpoint()

    results = [
        v["result"] for v in records.values()
        if v.get("status") == "analyzed"
        and v.get("candidate")
        and v.get("result")
    ]

    candidates = pd.DataFrame(results)
    if not candidates.empty:
        candidates = candidates.sort_values(
            ["score", "volume_ratio"], ascending=False
        ).reset_index(drop=True)

    status = pd.DataFrame([
        {k: v for k, v in rec.items() if k != "result"}
        for rec in records.values()
    ])

    summary = {
        "requested": len(rows),
        "processed": len(records),
        "analyzed": sum(v.get("status") == "analyzed" for v in records.values()),
        "failed": sum(v.get("status") == "failed" for v in records.values()),
        "candidates": len(candidates),
        "pending": max(0, len(set(keys)) - len(records)),
        "updated": state["updated"],
        "data_source": DATA_SOURCE_ID
    }

    return candidates, summary, status


def scan_universe_with_status(universe, limit=None, workers=6):
    rows = universe if limit is None else universe.head(int(limit))
    clear_progress()
    candidates, summary, status = scan_batch(
        rows, batch_size=len(rows), retry_failed=True, workers=workers
    )
    summary["status_rows"] = status
    return candidates, summary


def scan_universe(universe, limit=None, workers=6):
    return scan_universe_with_status(universe, limit, workers)[0]
    
