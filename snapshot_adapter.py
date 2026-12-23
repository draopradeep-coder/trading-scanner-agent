"""Translate the durable official scanner checkpoint into the dashboard schema."""
SOURCE = "NSE+BSE official UDiFF bhavcopy"

def _num(value, default=0.0):
    try:
        n = float(value)
        return n if n == n and abs(n) != float("inf") else default
    except (TypeError, ValueError):
        return default

def _stars(score):
    return 5 if score >= 85 else 4 if score >= 70 else 3 if score >= 55 else 2 if score >= 40 else 1

def _normalise_code(value):
    code = str(value or "").strip().upper().replace(",", "")
    if code.endswith(".0") and code[:-2].isdigit():
        code = code[:-2]
    return code.removesuffix(".NS").removesuffix(".BO")


def _load_company_name_lookup():
    # The cached resolver enriches older checkpoints whose BSE records only
    # contain numeric scrip codes, using current BSE/FYERS security masters.
    try:
        from trade_plan_helpers import _company_name_map
        return _company_name_map()
    except Exception:
        return {}


def build_app_snapshot(progress):
    if not isinstance(progress, dict) or progress.get("data_source") != SOURCE:
        return None
    records = progress.get("records")
    if not isinstance(records, dict) or not records:
        return None
    analysed, failures, universe_rows = [], [], []
    previous = progress.get("previous_session") or {}
    previous_candidates = previous.get("candidates", []) if isinstance(previous, dict) else []
    previous_by_key = {
        f"{str(item.get('exchange', '')).upper()}:{str(item.get('symbol', '')).upper()}": item
        for item in previous_candidates if isinstance(item, dict)
    }
    company_names = _load_company_name_lookup()
    scan_date = str(progress.get("scan_date", ""))
    exchange_counts = {"NSE": 0, "BSE": 0}
    for key, record in records.items():
        if not isinstance(record, dict):
            continue
        exchange, _, symbol = str(key).partition(":")
        exchange = exchange.upper()
        if exchange in exchange_counts:
            exchange_counts[exchange] += 1
        result = record.get("result") if isinstance(record.get("result"), dict) else {}
        symbol = str(result.get("symbol") or record.get("symbol") or symbol).strip().upper()
        if not symbol:
            continue
        status = str(record.get("status", "pending")).lower()
        company_name = str(record.get("company_name") or result.get("company_name") or "").strip()
        if company_name.lower() in ("nan", "none", "null") or company_name.isdigit():
            company_name = ""
        if not company_name:
            company_name = company_names.get((exchange, _normalise_code(symbol)), "")
        display_name = company_name or f"Name unavailable ({symbol})"
        universe_rows.append({"Company": display_name, "Symbol": symbol, "Exchange": exchange,
                              "Status": status,
                              "Last data date": result.get("data_date", progress.get("scan_date", ""))})
        if status == "failed":
            failures.append({"Company": display_name, "Symbol": symbol, "Exchange": exchange,
                             "Reason": str(record.get("reason", "Analysis failed"))[:180],
                             "Time": progress.get("updated", "")})
        if status != "analyzed" or not result:
            continue
        # Do not let old per-stock last-trade rows leak into current-session
        # recommendations, even when the overall checkpoint scan is recent.
        from scanner_engine import _saved_data_date
        result_date = _saved_data_date(result.get("data_date"))
        if result_date is None or result_date.isoformat() != scan_date:
            continue
        score = int(_num(result.get("score")))
        prior = previous_by_key.get(f"{exchange}:{symbol}")
        selection_status = "RETAINED" if prior else "NEW"
        score_change = score - int(_num(prior.get("score"))) if prior else None
        entry, stop = _num(result.get("entry")), _num(result.get("stop_loss"))
        t1, t2, t3 = (_num(result.get("target" + str(n))) for n in (1, 2, 3))
        risk = entry - stop
        if entry <= 0 or risk <= 0 or t1 <= entry:
            continue
        breakout, trend = bool(result.get("breakout20")), bool(result.get("trend_up"))
        vol = _num(result.get("volume_ratio"))
        warnings = result.get("quality_warnings") or []
        reasons = []
        if trend:
            reasons.append("Close above SMA20 and SMA50")
        if breakout:
            reasons.append("20-session breakout")
        if vol >= 1.5:
            reasons.append("Volume at least 1.5x average")
        if not reasons:
            reasons.append("Technical score from official EOD OHLCV")
        analysed.append({
            "Company": display_name, "Symbol": symbol, "Exchange": exchange,
            "Selection": selection_status, "Score change": score_change,
            "Stars": _stars(score), "Score": score,
            "Price": _num(result.get("price")), "Previous close": _num(result.get("previous_close")),
            "Change %": _num(result.get("change_pct"), default=None),
            "Above EMA 20": _num(result.get("price")) > _num(result.get("sma20")),
            "Above EMA 50": _num(result.get("price")) > _num(result.get("sma50")),
            "Trend": "UP" if trend else "NOT CONFIRMED", "RSI": _num(result.get("rsi14")),
            "Volume ratio": vol, "Breakout": breakout, "Entry ref": entry, "Stop-loss": stop,
            "T1": t1, "T2": t2, "T3": t3, "Risk/reward": round((t1-entry)/risk, 2),
            "ATR": _num(result.get("atr14")), "Setup": result.get("setup", "EOD technical setup"),
            "Reason": "; ".join(reasons),
            "Risks": "; ".join(str(x) for x in warnings) or "Daily-bar reference; wait for live confirmation",
            "Data time": result.get("data_date", progress.get("scan_date", "")),
        })
    # Prefer a genuinely new or improving setup over an unchanged repeat
    # when quality is otherwise close. This is a small tie-break penalty, not
    # forced rotation: a materially stronger retained setup can still rank first.
    def ranking_key(row):
        unchanged_repeat_penalty = (
            3 if row["Selection"] == "RETAINED"
            and (row["Score change"] is None or row["Score change"] <= 0)
            else 0
        )
        return (
            row["Score"] - unchanged_repeat_penalty,
            row["Breakout"],
            row["Volume ratio"],
            row["Score change"] if row["Score change"] is not None else 0,
        )

    analysed.sort(key=ranking_key, reverse=True)
    # Breadth is computed from all successfully analysed stocks, not only candidates.
    changes = [r["Change %"] for r in analysed if r.get("Change %") is not None]
    advancing = sum(value > 0 for value in changes)
    declining = sum(value < 0 for value in changes)
    unchanged = sum(value == 0 for value in changes)
    ad_ratio = round(advancing / declining, 2) if declining else "—"
    breadth_class = ("—" if not changes or not declining else
                     "Positive" if ad_ratio >= 1.5 else
                     "Negative" if ad_ratio <= 0.67 else "Mixed")
    total = max(int(_num(progress.get("universe_total"))), len(records))
    done = sum(1 for r in records.values() if isinstance(r, dict) and r.get("status") in ("analyzed", "failed"))
    pending = max(total-done, 0)
    analysed_count = sum(1 for r in records.values() if isinstance(r, dict) and r.get("status") == "analyzed")
    failed_count = len(failures)
    complete = pending == 0 and done >= total
    scan_date, updated = str(progress.get("scan_date", "")), str(progress.get("updated", ""))
    # Keep the trade-plan tables selective: a broad technical score alone is
    # not enough to qualify a stock for a trade idea.
    severe_warnings = (
        "ATR fallback used", "Price extended >8% above SMA20",
        "Price more than 2 ATR above SMA20", "RSI overbought",
        "Stop distance exceeds 8% of entry",
    )
    def clean_risk(row):
        return not any(
            any(str(warning).startswith(prefix) for prefix in severe_warnings)
            for warning in (row.get("Risks") or "").split("; ")
        )

    intraday = [
        r for r in analysed
        if r["Score"] >= 70 and r["Breakout"] and r["Trend"] == "UP"
        and r["Volume ratio"] >= 1.5 and 50 <= r["RSI"] <= 70
        and clean_risk(r)
    ]
    swing = [
        r for r in analysed
        if r["Score"] >= 70 and r["Trend"] == "UP"
        and 45 <= r["RSI"] <= 70 and clean_risk(r)
    ]
    # Strong technical setups rejected only for overextension are shown
    # separately as watchlist candidates, never as approved trade entries.
    overextension_warnings = (
        "Price extended >8% above SMA20",
        "Price more than 2 ATR above SMA20",
    )
    other_severe_warnings = (
        "ATR fallback used", "RSI overbought",
        "Stop distance exceeds 8% of entry",
    )
    intraday_watchlist = [
        r for r in analysed
        if r["Score"] >= 70 and r["Breakout"] and r["Trend"] == "UP"
        and r["Volume ratio"] >= 1.5 and 50 <= r["RSI"] <= 70
        and any(str(w).startswith(overextension_warnings)
                for w in (r.get("Risks") or "").split("; "))
        and not any(str(w).startswith(other_severe_warnings)
                    for w in (r.get("Risks") or "").split("; "))
    ]

    # Keep strict A-grade setups separate, then fill the user-facing intraday
    # list with ranked developing continuation candidates. Never force-fill
    # from stale, weak-trend, overextended, overbought, or high-risk rows.
    intraday_approved = []
    for row in intraday:
        approved = dict(row)
        approved["Setup"] = "A-grade intraday breakout"
        approved["Risks"] = "; ".join(filter(None, [
            "A-GRADE setup; EOD reference only — wait for live confirmation",
            row.get("Risks", ""),
        ]))
        intraday_approved.append(approved)

    approved_keys = {(r["Exchange"], r["Symbol"]) for r in intraday}
    developing_source = [
        r for r in analysed
        if r["Score"] >= 55 and r["Trend"] == "UP"
        and r["Volume ratio"] >= 1.0 and 45 <= r["RSI"] <= 70
        and clean_risk(r)
        and (r["Exchange"], r["Symbol"]) not in approved_keys
    ]
    intraday_developing = []
    for row in developing_source:
        gaps = []
        if row["Score"] < 70:
            gaps.append("score below A-grade 70")
        if not row["Breakout"]:
            gaps.append("20-session breakout not confirmed")
        if row["Volume ratio"] < 1.5:
            gaps.append("volume below A-grade 1.5x")
        if row["RSI"] < 50:
            gaps.append("RSI below A-grade range")
        developing = dict(row)
        developing["Setup"] = "Developing intraday continuation"
        developing["Reason"] = "; ".join(filter(None, [
            row.get("Reason", ""),
            "Developing candidate: " + ", ".join(gaps) if gaps else "Developing candidate; needs live confirmation",
        ]))
        developing["Risks"] = "; ".join(filter(None, [
            row.get("Risks", ""),
            "DEVELOPING — not an A-grade approved trade; wait for live confirmation",
        ]))
        intraday_developing.append(developing)

    # Preserve all A-grade rows first, then use the strongest developing
    # rows to target 5–10 total candidates. Fewer are returned if fewer pass.
    intraday_candidates = (intraday_approved + intraday_developing)[:10]
    intraday_budget_pool = intraday_approved + intraday_developing

    return {
        "scan_date": scan_date, "source": SOURCE, "data_type": "official_eod",
        "last_updated": updated, "scan_status": "complete" if complete else "partial",
        "coverage": {"Universe": total, "NSE stocks": exchange_counts["NSE"],
                     "BSE stocks": exchange_counts["BSE"], "Analysed": analysed_count,
                     "Failed": failed_count, "Pending": pending},
        "intraday": intraday_candidates, "swing": swing[:10],
        "intraday_approved": intraday_approved[:10],
        "intraday_developing": intraday_developing[:10],
        "intraday_watchlist": intraday_watchlist[:10],
        "intraday_budget_pool": intraday_budget_pool, "intraday_approved_budget_pool": intraday_approved,
        "swing_budget_pool": swing,
        "recommendations": analysed[:500],
        "previous_session": {"scan_date": previous.get("scan_date") if isinstance(previous, dict) else None,
                             "candidate_count": len(previous_candidates)},
        "universe": universe_rows, "failures": failures,
        "history": [{"Scan date": scan_date, "Started": progress.get("scan_started_at", ""),
                     "Finished": updated, "Analysed": analysed_count, "Failed": failed_count,
                     "Status": "Complete" if complete else "Partial"}],
        "breadth": {"Advancing": advancing, "Declining": declining, "Unchanged": unchanged,
                    "A/D ratio": ad_ratio,
                    "Above EMA 20": sum(1 for r in analysed if r["Above EMA 20"]),
                    "Above EMA 50": sum(1 for r in analysed if r["Above EMA 50"]),
                    "Stocks with valid data": len(analysed), "Stocks with change data": len(changes),
                    "Classification": breadth_class},
        "market": {}, "sectors": [], "analyzer": [], "backtest": {},
    }

def load_official_snapshot():
    try:
        from scanner_engine import load_progress
        return build_app_snapshot(load_progress())
    except Exception:
        return None
