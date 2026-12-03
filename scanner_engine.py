
"""Daily technical scanner for NSE/BSE cash equities; resumable local progress."""
import json, os, time, hashlib
from datetime import datetime
from zoneinfo import ZoneInfo
from concurrent.futures import ThreadPoolExecutor, as_completed
import pandas as pd
import numpy as np

STATE_FILE = "scanner_progress.json"
LEGACY_BACKUP_FILE = "scanner_progress_yahoo_legacy_backup.json"
DATA_SOURCE_ID = "NSE+BSE official UDiFF bhavcopy"
_MARKET_HISTORY_CACHE = None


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


def _scan_one_status(row):
    symbol = str(row.get("symbol", "")).strip()
    exchange = str(row.get("exchange", "")).upper()
    symbol = symbol.upper().strip().removesuffix(".NS").removesuffix(".BO")

    if symbol in ("", "NAN", "NONE", "NULL", "<NA>"):
        return {"status": "failed", "reason": "Invalid symbol"}
    if exchange not in ("NSE", "BSE"):
        return {"status": "failed", "reason": "Invalid exchange"}

    ticker = symbol + (".NS" if exchange == "NSE" else ".BO")
    df = None
    last_error = ""

    # Avoid rapid-fire requests to Yahoo from Streamlit Cloud; its shared IPs
    # are commonly throttled. Use paced retries and treat empty data explicitly.
    for attempt in range(2):
        try:
            df = yf.download(
                ticker, period="6mo", interval="1d",
                auto_adjust=True, progress=False, threads=False, timeout=12
            )
            if df is not None and not df.empty and len(df) >= 55:
                break
            last_error = "Empty response / insufficient daily history"
        except Exception as e:
            last_error = (type(e).__name__ + ": " + str(e))[:180]
        if attempt == 0:
            time.sleep(4)

    if df is None or df.empty or len(df) < 55:
        return {"status": "failed", "reason": last_error or "Insufficient data"}

    try:
        if isinstance(df.columns, pd.MultiIndex):
            # Select requested ticker explicitly if present; support both layouts.
            ticker_levels = [
                level for level in range(df.columns.nlevels)
                if ticker in set(map(str, df.columns.get_level_values(level)))
            ]
            if ticker_levels:
                df = df.xs(ticker, axis=1, level=ticker_levels[0], drop_level=True)
            if isinstance(df.columns, pd.MultiIndex):
                field_names = {"Open", "High", "Low", "Close", "Volume"}
                chosen_level = next(
                    (level for level in range(df.columns.nlevels)
                     if field_names.intersection(set(map(str, df.columns.get_level_values(level))))),
                    0
                )
                df.columns = df.columns.get_level_values(chosen_level)

        required = ("Close", "High", "Low", "Volume")
        missing = [field for field in required if field not in df.columns]
        if missing:
            return {"status": "failed", "reason": "Missing OHLCV fields: " + ", ".join(missing)}

        # Yahoo can include a partial/latest daily candle or sparse rows. Clean
        # OHLCV together before calculating indicators so NaNs/infinities in
        # an otherwise long history do not invalidate the entire symbol.
        clean = df.loc[:, list(required)].copy()
        for field in required:
            clean[field] = pd.to_numeric(clean[field], errors="coerce")
        clean = clean.replace([np.inf, -np.inf], np.nan).dropna(subset=list(required))
        clean = clean[
            (clean["Close"] > 0) & (clean["High"] > 0)
            & (clean["Low"] > 0) & (clean["Volume"] >= 0)
        ]
        if len(clean) < 55:
            return {"status": "failed", "reason": "Insufficient valid OHLCV history"}

        close, high, low, volume = [clean[c].astype(float) for c in required]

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

        # Some thinly traded Indian cash equities have repeated/flat OHLC
        # candles, which can produce a zero or missing ATR despite valid
        # close/SMA history. Keep the stock analyzable with a conservative
        # 1% price-range floor rather than marking thousands of valid rows
        # as failed. Invalid price or moving averages remain hard failures.
        if not all(np.isfinite(x) and x > 0 for x in [price, sma20, sma50]):
            return {
                "status": "failed",
                "reason": (
                    f"Invalid core data: price={price}, "
                    f"sma20={sma20}, sma50={sma50}"
                )[:180],
            }
        atr_fallback = not np.isfinite(atr) or atr <= 0
        if atr_fallback:
            atr = max(price * 0.01, 0.05)

        volratio = float(volume.iloc[-1] / avgvol) if avgvol and np.isfinite(avgvol) else 0
        if not np.isfinite(volratio):
            volratio = 0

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
        risk_pct = (risk / entry * 100) if entry > 0 else 0.0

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
            quality_warnings.append(
                "Awaiting close above prior 20-session high for breakout confirmation"
            )

        result = {
            "symbol": symbol,
            "exchange": exchange,
            "ticker": ticker,
            "price": round(price, 2),
            "rsi14": round(rsi, 1),
            "atr14": round(atr, 2),
            "volume_ratio": round(volratio, 2),
            "sma20": round(sma20, 2),
            "sma50": round(sma50, 2),
            "breakout20": bool(breakout),
            "trend_up": bool(trend),
            "score": score,
            "tier": _tier(score),
            "entry": round(entry, 2),
            "stop_loss": round(stop, 2),
            "target1": round(entry + risk, 2),
            "target2": round(entry + 2 * risk, 2),
            "target3": round(entry + 3 * risk, 2),
            "setup": "Swing / momentum (daily data)",
            "quality_warnings": quality_warnings,
            "extension_pct": round(extension_pct, 2),
            "atr_above_sma20": round(atr_above_sma20, 2),
            "risk_pct": round(risk_pct, 2)
        }

        return {"status": "analyzed", "result": result, "candidate": score >= 40}

    except Exception as e:
        return {"status": "failed", "reason": str(e)[:180]}


def load_progress():
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def clear_progress():
    try:
        os.remove(STATE_FILE)
    except FileNotFoundError:
        pass


def _canonical_key(row):
    exchange = str(row.get("exchange", "")).strip().upper()
    symbol = str(row.get("symbol", "")).strip().upper()
    symbol = symbol.removesuffix(".NS").removesuffix(".BO")
    return f"{exchange}:{symbol}"


def scan_batch(universe, batch_size=200, retry_failed=False, workers=2):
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
    state = load_progress() or {}
    scan_date = datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat()

    # Keep legacy Yahoo results as an audit backup, but never count them as
    # official exchange-data coverage.
    source_changed = bool(state.get("records")) and state.get("data_source") != DATA_SOURCE_ID
    if source_changed and not os.path.exists(LEGACY_BACKUP_FILE):
        try:
            with open(LEGACY_BACKUP_FILE, "w", encoding="utf-8") as handle:
                json.dump(state, handle, ensure_ascii=False)
        except OSError:
            pass

    # Retain the official-source checkpoint across midnight.
    if state.get("universe_fingerprint") != fingerprint or state.get("data_source") != DATA_SOURCE_ID:
        state = {
            "records": {},
            "universe_total": len(rows),
            "universe_fingerprint": fingerprint,
            "data_source": DATA_SOURCE_ID,
            "scan_date": scan_date,
            "scan_started_at": datetime.now(ZoneInfo("Asia/Kolkata")).isoformat()
        }

    records = state.get("records", {})
    state["universe_total"] = len(rows)
    state["universe_fingerprint"] = fingerprint
    state.setdefault("scan_date", scan_date)
    state.setdefault("scan_started_at", datetime.now(ZoneInfo("Asia/Kolkata")).isoformat())
    pending = []
    failed_retry_queue = []

    for i, row in enumerate(rows):
        key = _canonical_key(row)
        existing = records.get(key)

        if existing and existing.get("status") == "analyzed":
            continue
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

    # Bounded concurrency avoids slow sequential batches and limits provider load.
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
        futures = {pool.submit(_scan_one_status, row): (i, key, row) for i, key, row in pending}
        for future in as_completed(futures):
            i, key, row = futures[future]
            try:
                outcome = future.result()
            except Exception as exc:
                outcome = {"status": "failed", "reason": str(exc)[:180]}
            previous = records.get(key, {})
            records[key] = {
                "symbol": str(row.get("symbol", "")),
                "exchange": str(row.get("exchange", "")),
                "retry_count": int(previous.get("retry_count", 0)) + (1 if previous.get("status") == "failed" else 0),
                "status": outcome["status"],
                "reason": outcome.get("reason", ""),
                "candidate": bool(outcome.get("candidate", False)),
                "result": outcome.get("result")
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
        "updated": state["updated"]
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
    
