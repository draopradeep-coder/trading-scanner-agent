import streamlit as st
from ui_theme import apply_theme
import pandas as pd
import json
import hashlib
from universe import load_full_universe
from scanner_engine import scan_batch, load_progress, clear_progress
from market_regime import detect_market_regime
from paper_signal_journal import record_signal, load_journal

st.set_page_config(page_title="TraderPrp | Automatic Scanner",layout="wide")

apply_theme()
st.title("Automatic Stock Scanner")
st.caption("Daily-bar momentum and swing candidates across the loaded NSE/BSE cash-equity universe. Not intraday live signals.")
st.caption("Scanner data: official NSE/BSE CM-UDiFF daily bhavcopy archives | no Yahoo Finance price feed")

def canonical_stock_key(row):
    exchange = str(row.get("exchange", "")).strip().upper()
    symbol = str(row.get("symbol", "")).strip().upper()
    symbol = symbol.removesuffix(".NS").removesuffix(".BO")
    return f"{exchange}:{symbol}"

@st.cache_data(ttl=3600,show_spinner=False)
def get_universe():
    return load_full_universe()

@st.cache_data(ttl=1800,show_spinner=False)
def get_regime():
    return detect_market_regime()

try:
    regime=get_regime()
    st.subheader("Market Regime")
    name=regime.get("regime","UNKNOWN")
    if name=="BULLISH": st.success("Market Regime: BULLISH - scanner will show qualifying candidates.")
    elif name=="BEARISH": st.error("Market Regime: BEARISH - new candidate recommendations are suppressed.")
    elif name=="SIDEWAYS / MIXED": st.warning("Market Regime: SIDEWAYS / MIXED - only stronger A+/A tier candidates will be shown.")
    else: st.info("Market regime unavailable - filtering will not be applied.")
    detail=regime.get("details",{})
    if detail:
        cols=st.columns(len(detail))
        for col,(idx,values) in zip(cols,detail.items()):
            col.metric(idx,f"{values['price']:,.2f}",f"20d: {values['change20']*100:+.2f}%")
            col.caption(f"SMA20 {values['sma20']:,.2f} | SMA50 {values['sma50']:,.2f}")
    st.caption(regime.get("message",""))
    if regime.get("issues"):
        for issue in regime["issues"]: st.caption(issue)
except Exception as e:
    regime={"regime":"UNKNOWN","details":{},"issues":[str(e)]}
    st.warning(f"Market regime detection failed: {e}")

@st.cache_data(ttl=3600,show_spinner=False)
def get_universe_data(cache_version="bse-fallback-v3"):
    # cache_version intentionally invalidates older NSE-only universe cache entries.
    return load_full_universe()

st.subheader("Stock Universe JSON fallback")
st.caption("If exchange masters fail, upload a JSON list. Supported: list of rows or object containing stocks/universe/data. Each row needs symbol and exchange (NSE/BSE).")
uploaded_universe = st.file_uploader("Upload stock-universe JSON", type=["json"], key="stock_universe_json_upload")
manual_universe = None
if uploaded_universe is not None:
    try:
        payload = json.load(uploaded_universe)
        if isinstance(payload, dict):
            payload = payload.get("stocks", payload.get("universe", payload.get("data", payload)))
        if isinstance(payload, dict):
            payload = list(payload.values())
        if not isinstance(payload, list):
            raise ValueError("JSON must contain a list of stock rows.")
        rows=[]
        for item in payload:
            if not isinstance(item, dict): continue
            symbol=str(item.get("symbol",item.get("SYMBOL",item.get("ticker",item.get("code",""))))).strip()
            exchange=str(item.get("exchange",item.get("EXCHANGE",""))).strip().upper()
            if exchange in ("12","BSE"): exchange="BSE"
            if exchange in ("1","NSE"): exchange="NSE"
            name=str(item.get("name",item.get("NAME",item.get("company","")))).strip()
            if symbol and exchange in ("NSE","BSE"):
                rows.append({"symbol":symbol,"name":name,"isin":str(item.get("isin","")),"exchange":exchange,"series":str(item.get("series","EQ"))})
        manual_universe=pd.DataFrame(rows)
        if not manual_universe.empty:
            manual_universe["symbol"]=manual_universe["symbol"].astype(str).str.strip().str.upper().str.removesuffix(".NS").str.removesuffix(".BO")
            manual_universe["exchange"]=manual_universe["exchange"].astype(str).str.strip().str.upper()
            manual_universe=manual_universe.drop_duplicates(["exchange","symbol"]).reset_index(drop=True)
        if manual_universe.empty: raise ValueError("No valid NSE/BSE rows. Each row needs symbol and exchange.")
        st.success(f"JSON validated: {len(manual_universe):,} unique stocks.")
    except Exception as exc:
        st.error(f"Stock-universe JSON error: {exc}")
        manual_universe=None

try:
    if manual_universe is not None:
        universe,source_errors=manual_universe,["Stock universe supplied by uploaded JSON."]
    else:
        universe,source_errors=get_universe_data("bse-fallback-v3")
except Exception as e:
    st.error(f"Unable to load exchange universe. Upload a JSON stock list above to continue. Details: {e}")
    st.stop()
if source_errors:
    fallback_notes=[str(error) for error in source_errors if "fallback." in str(error)]
    other_errors=[str(error) for error in source_errors if "fallback." not in str(error)]
    if fallback_notes:
        st.info("BSE primary API was unavailable, but the alternate daily BSE equity master loaded successfully.")
        for note in fallback_notes: st.caption(note)
    if other_errors:
        st.warning("Some exchange sources failed; scan coverage may be partial.")
        for error in other_errors: st.caption(error)
total=len(universe)
st.metric("Universe loaded",total)
st.caption("Universe size is not completed scan coverage. Local scan checkpoints are stored in scanner_progress.json.")

@st.cache_data(ttl=30, show_spinner=False)
def load_background_progress():
    import requests
    url = "https://raw.githubusercontent.com/draopradeep-coder/trading-scanner-agent/scanner-state/scanner_progress.json"
    response = requests.get(url, timeout=12)
    if response.status_code == 404:
        return None
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict) or not isinstance(payload.get("records"), dict):
        raise ValueError("Background scanner checkpoint has an invalid format.")
    return payload

try:
    background_progress = load_background_progress()
except Exception as exc:
    background_progress = None
    st.warning(f"Background scanner progress is temporarily unavailable: {exc}")

if background_progress:
    bg_records = background_progress.get("records", {})
    bg_analyzed = sum(item.get("status") == "analyzed" for item in bg_records.values())
    bg_failed = sum(item.get("status") == "failed" for item in bg_records.values())
    bg_pending = max(0, total - len(bg_records))
    st.subheader("Background Scan (independent worker)")
    bg1, bg2, bg3, bg4 = st.columns(4)
    bg1.metric("Universe", total)
    bg2.metric("Analyzed", bg_analyzed, f"{bg_analyzed / max(total, 1) * 100:.1f}% coverage")
    bg3.metric("Failed", bg_failed)
    bg4.metric("Not yet scanned", bg_pending)
    st.progress(min(1.0, bg_analyzed / max(total, 1)))
    st.caption(f"Background checkpoint: {background_progress.get('updated', 'unknown')} | Scan date: {background_progress.get('scan_date', 'unknown')}")
elif background_progress is None:
    st.info("Background worker has not published its first checkpoint yet. The separate local worker is started by start_mac.command.")


# Full technical-results backup and guarded restore; separate from status-only CSV.
with st.expander("Full scanner backup / restore", expanded=False):
    current_progress = load_progress()
    if current_progress and current_progress.get("records"):
        backup_bytes = json.dumps(current_progress, ensure_ascii=False, indent=2, default=str).encode("utf-8")
        st.download_button(
            "Download FULL scanner results JSON",
            backup_bytes,
            "TraderPrp_Full_Scanner_Backup.json",
            "application/json",
            use_container_width=True,
        )
        st.caption(f"Backup includes {len(current_progress.get('records', {})):,} complete stock records, including technical results where available.")
    else:
        st.info("No scanner progress is available to export yet.")

    uploaded_backup = st.file_uploader(
        "Restore a previously downloaded full scanner backup",
        type=["json"],
        key="full_scanner_backup_upload",
    )
    if uploaded_backup is not None and st.button("Validate and restore scanner backup", key="restore_full_scanner_backup"):
        try:
            restored = json.load(uploaded_backup)
            restored_records = restored.get("records")
            if not isinstance(restored_records, dict):
                raise ValueError("Backup does not contain a valid records object.")
            # Match scanner_engine fingerprinting: canonicalize and deduplicate keys,
            # preserving the first row/order exactly as scan_batch does.
            universe_keys = []
            seen_keys = set()
            for row in universe.to_dict("records"):
                key = canonical_stock_key(row)
                if key not in seen_keys:
                    seen_keys.add(key)
                    universe_keys.append(key)
            expected_fingerprint = hashlib.sha256("\n".join(universe_keys).encode()).hexdigest()
            if restored.get("universe_fingerprint") != expected_fingerprint:
                raise ValueError("This backup belongs to a different stock-universe snapshot. Existing progress was not changed.")
            temp_path = "scanner_progress.restore.tmp"
            with open(temp_path, "w", encoding="utf-8") as handle:
                json.dump(restored, handle, ensure_ascii=False)
            import os
            os.replace(temp_path, "scanner_progress.json")
            st.success(f"Restored {len(restored_records):,} scanner records. Reload the page to view them.")
            st.rerun()
        except Exception as exc:
            st.error(f"Backup restore failed: {exc}")
# Prevent prior-day session-state candidate tables from being displayed as fresh.
from datetime import datetime
from zoneinfo import ZoneInfo
today_ist = datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat()
if st.session_state.get("scanner_display_date") != today_ist:
    st.session_state.pop("scan_candidates", None)
    st.session_state.pop("scan_summary", None)
    st.session_state.pop("scan_status", None)
    st.session_state["scanner_display_date"] = today_ist

progress=load_progress()
if progress and progress.get("records"):
    st.info(
        f"Saved scan checkpoint: {len(progress['records']):,} records "
        f"(started {progress.get('scan_date', 'date unknown')}). "
        "Progress is preserved across midnight; official exchange daily archives are cached locally and can be refreshed for a new trading session."
    )
c1,c2,c3,c4=st.columns(4)
with c1: resume=st.button("Scan Next 1000",type="primary",use_container_width=True)
with c2: scan_all=st.button("Generate Tomorrow Recommendations (Scan All)",use_container_width=True)
with c3: retry=st.button("Retry Failed",use_container_width=True)
with c4: fresh=st.button("Start Fresh",use_container_width=True)
if scan_all:
    st.session_state["auto_scan_all"] = True
    st.session_state["auto_retry_mode"] = False
    st.session_state["auto_retry_pass"] = 0
if fresh:
    st.session_state["auto_scan_all"] = False
    st.session_state["auto_retry_mode"] = False
    clear_progress()
    st.success("Progress cleared. Press Scan Next 1000 or Scan All Remaining.")

should_scan = resume or retry or st.session_state.get("auto_scan_all", False) or st.session_state.get("auto_retry_mode", False)
if should_scan:
    auto_mode = bool(st.session_state.get("auto_scan_all", False))
    retry_mode = bool(retry or st.session_state.get("auto_retry_mode", False))
    try:
        # Use meaningful resumable batches; each completed symbol is checkpointed.
        # 32 stocks balances throughput against Streamlit request duration.
        batch_size = 32 if auto_mode or retry_mode else 1000
        before = load_progress() or {}
        before_count = len(before.get("records", {}))
        with st.spinner(f"Scanning batch of up to {batch_size} stocks and saving checkpoint..."):
            candidates, summary, status = scan_batch(universe, batch_size=batch_size, retry_failed=retry_mode, workers=4)
        st.session_state["scan_candidates"] = candidates
        st.session_state["scan_summary"] = summary
        st.session_state["scan_status"] = status
        st.session_state["scan_last_batch"] = summary
        if auto_mode:
            if summary.get("pending", 0) > 0:
                if len((load_progress() or {}).get("records", {})) <= before_count:
                    st.session_state["auto_scan_all"] = False
                    st.error("Scan continuation stopped safely: this batch did not advance saved records. Use Retry Failed or resume later.")
                else:
                    st.session_state["auto_scan_all"] = True
                    st.rerun()
            else:
                # After the first complete pass, automatically retry failed rows once.
                # This catches transient official archive retrieval or data parsing failures
                # without requiring the user to press a separate Retry button.
                st.session_state["auto_scan_all"] = False
                saved = load_progress() or {}
                failed_untried = sum(
                    1 for rec in saved.get("records", {}).values()
                    if rec.get("status") == "failed"
                    and int(rec.get("retry_count", 0)) < 1
                )
                if failed_untried:
                    st.session_state["auto_retry_mode"] = True
                    st.info(f"Initial scan complete. Automatically retrying {failed_untried} failed stocks...")
                    st.rerun()
                else:
                    st.session_state["auto_retry_mode"] = False
                    if summary.get("failed", 0) > 0:
                        st.warning(f"Scan finished. {summary.get('failed', 0)} stocks remain failed after retry.")
                    else:
                        st.success("Scan All finished: every stock was successfully analyzed.")
        elif retry_mode:
            saved = load_progress() or {}
            recs = saved.get("records", {}).values()
            untried = sum(1 for rec in recs if rec.get("status") == "failed" and int(rec.get("retry_count", 0)) < 1)
            if untried:
                st.session_state["auto_retry_mode"] = True
                st.rerun()
            st.session_state["auto_retry_mode"] = False
            st.success("Retry pass finished. Remaining failures are listed separately.")
    except Exception as e:
        st.session_state["auto_scan_all"] = False
        st.session_state["auto_retry_mode"] = False
        st.error(f"Scanner batch failed; saved progress is preserved: {e}")
progress=load_progress()
if progress:
    records=progress.get("records",{})
    analyzed=sum(x.get("status")=="analyzed" for x in records.values())
    failed=sum(x.get("status")=="failed" for x in records.values())
    remaining=max(0,total-len(records))
    a,b,c,d=st.columns(4)
    a.metric("Universe",total)
    b.metric("Successfully analyzed",analyzed, f"{analyzed/max(total,1)*100:.1f}% coverage")
    c.metric("Failed / retryable",failed)
    d.metric("Not yet scanned",remaining)
    st.progress(min(1.0,analyzed/max(total,1)))
    if remaining==0 and failed==0:
        st.success("All stocks in this loaded universe were successfully analyzed.")
    elif remaining==0:
        st.warning(f"Recorded all universe symbols, but {failed} failed data retrieval/analysis and are NOT counted as successfully covered.")
    else:
        st.info(f"Successfully analyzed {analyzed} of {total} loaded stocks. {remaining} are unscanned and {failed} failed.")
    st.caption(f"Last saved: {progress.get('updated','unknown')} | Batch size: 1000 | Failed records are separate from unscanned stocks")
candidates=st.session_state.get("scan_candidates")
if candidates is None and progress:
    candidates=pd.DataFrame([x.get("result") for x in progress.get("records",{}).values() if x.get("status")=="analyzed" and x.get("candidate") and x.get("result")])
if candidates is not None and not candidates.empty:
    # Resolve BSE numeric scrip codes from the same security master already loaded
    # above; avoid a second network request that may fail on Streamlit Cloud.
    name_lookup = {}
    for security in universe.to_dict("records"):
        key = (
            str(security.get("exchange", "")).strip().upper(),
            str(security.get("symbol", "")).strip().upper().removesuffix(".NS").removesuffix(".BO").removesuffix(".0"),
        )
        label = str(security.get("name", "")).strip()
        if key[0] and key[1] and label and label.lower() not in ("nan", "none"):
            name_lookup[key] = label
    candidates = candidates.copy()
    saved_names = candidates.get("company_name", pd.Series("", index=candidates.index)).fillna("").astype(str).str.strip()
    candidates["company_name"] = candidates.apply(
        lambda row: (
            saved_names.loc[row.name]
            if saved_names.loc[row.name] and not saved_names.loc[row.name].isdigit()
            else name_lookup.get((
                str(row.get("exchange", "")).strip().upper(),
                str(row.get("symbol", "")).strip().upper().removesuffix(".NS").removesuffix(".BO").removesuffix(".0"),
            ), "Name unavailable (" + str(row.get("symbol", "")) + ")")
        ),
        axis=1,
    )
    # Older checkpoints may have only BSE numeric codes. Use the shared
    # ISIN/ticker-enriched resolver for those unresolved legacy rows.
    unresolved_bse = (
        candidates["exchange"].astype(str).str.upper().eq("BSE")
        & candidates["company_name"].astype(str).str.startswith("Name unavailable")
    )
    if unresolved_bse.any():
        from trade_plan_helpers import _attach_company_names
        resolved = _attach_company_names(candidates.loc[unresolved_bse])
        candidates.loc[unresolved_bse, "company_name"] = resolved["company_name"]
    if "tier" not in candidates.columns:
        candidates["tier"]=candidates["score"].apply(lambda x:"A+" if x>=85 else "A" if x>=70 else "B" if x>=55 else "C")
    candidates=candidates.sort_values(["score","volume_ratio"],ascending=False).reset_index(drop=True)
    from datetime import timedelta
    next_market_day = datetime.now(ZoneInfo("Asia/Kolkata")).date() + timedelta(days=1)
    while next_market_day.weekday() >= 5:
        next_market_day += timedelta(days=1)
    st.subheader(f"Tomorrow's Stock Recommendations | {next_market_day.strftime('%d %b %Y')}")
    st.caption("Ranked daily-bar setups for the next weekday session. Exchange holidays are not automatically verified.")
    st.caption("Default recommendations show A+/A tiers only; ratings measure indicator confluence, not probability.")
    st.caption("Plan status is research only, not a live trigger. Confirm price/volume before paper entry. Results may be incomplete if universe scanning is unfinished.")
    f1,f2=st.columns(2)
    tier_filter=f1.multiselect("Recommendation tiers",["A+","A","B","C"],default=["A+","A"])
    exchange=f2.selectbox("Exchange filter",["All","NSE","BSE"])
    view=candidates[candidates["tier"].isin(tier_filter)].copy()
    if exchange!="All": view=view[view["exchange"]==exchange]
    regime_name=regime.get("regime","UNKNOWN")
    if regime_name=="BEARISH":
        st.warning("Bearish market filter: candidate recommendations are hidden. You can still inspect scan progress.")
        view=view.iloc[0:0]
    elif regime_name=="SIDEWAYS / MIXED":
        view=view[view["tier"].isin(["A+","A"])]
        st.info("Sideways/mixed market: showing A+/A tier only.")
    st.subheader("Position Sizing & Risk Planner")
    capital=st.number_input("Total trading capital available (INR)",min_value=1000,value=25000,step=5000)
    risk_pct=st.slider("Risk budget per trade (% of capital)",min_value=0.25,max_value=3.0,value=1.0,step=0.25)
    risk_budget=capital*risk_pct/100
    st.metric("Risk budget per trade",f"INR {risk_budget:,.2f}")
    view["risk_per_share"]=(view["entry"]-view["stop_loss"]).clip(lower=0)
    view["risk_budget"]=risk_budget
    view["risk_qty"]=view.apply(lambda r:int(risk_budget/r["risk_per_share"]) if r["risk_per_share"]>0 else 0,axis=1)
    view["capital_qty"]=view.apply(lambda r:int(capital/r["entry"]) if r["entry"]>0 else 0,axis=1)
    view["suggested_qty"]=view[["risk_qty","capital_qty"]].min(axis=1).astype(int)
    view["capital_required"]=view["suggested_qty"]*view["entry"]
    view["actual_risk"]=view["suggested_qty"]*view["risk_per_share"]
    view["profit_T1"]=view["suggested_qty"]*(view["target1"]-view["entry"])
    view["profit_T2"]=view["suggested_qty"]*(view["target2"]-view["entry"])
    view["profit_T3"]=view["suggested_qty"]*(view["target3"]-view["entry"])
    view["reward_risk_T1"]=(view["target1"]-view["entry"])/view["risk_per_share"].replace(0,float('nan'))
    view["plan_status"] = view.apply(lambda r: "WATCH - confirm breakout/volume" if r["tier"] in ["A+","A"] and not r.get("quality_warnings",[]) else "WATCH - caution / confirmation required",axis=1)
    st.caption("Share quantity is capped by both the selected risk budget and available capital (single-stock illustrative sizing).")
    st.metric("Candidates shown",len(view))
    columns=["company_name","symbol","exchange","tier","score","price","entry","stop_loss","target1","target2","target3","risk_per_share","suggested_qty","capital_required","actual_risk","profit_T1","profit_T2","profit_T3","reward_risk_T1","plan_status","quality_warnings","rsi14","volume_ratio"]
    st.dataframe(view[[x for x in columns if x in view.columns]],use_container_width=True,hide_index=True)
    st.subheader("Why Was This Stock Selected?")
    if not view.empty:
        choice=st.selectbox("Choose a candidate to explain",view["symbol"].astype(str).tolist())
        row=view[view["symbol"].astype(str)==choice].iloc[0]
        with st.expander(f"Setup breakdown: {choice}",expanded=True):
            st.markdown(f"**Score:** {int(row['score'])}/100 | **Tier:** {row['tier']}")
            checks=[
                ("Price above SMA20",bool(row.get("price",0)>row.get("sma20",0)), "Price above its 20-day average supports short-term trend."),
                ("SMA20 above SMA50",bool(row.get("sma20",0)>row.get("sma50",0)), "Trend alignment is a medium-term momentum confirmation."),
                ("20-day breakout",bool(row.get("breakout20",False)), "Price is above the previous 20-session high."),
                ("Relative volume >= 1.5",float(row.get("volume_ratio",0))>=1.5, f"Current daily volume is {float(row.get('volume_ratio',0)):.2f}x the 20-day average."),
                ("RSI in 50-70 zone",50<=float(row.get("rsi14",0))<=70, f"RSI(14): {float(row.get('rsi14',0)):.1f}."),
            ]
            for label,passed,detail in checks:
                st.write(("[PASS] " if passed else "[--] "),label,"-",detail)
            st.write(f"**ATR(14):** INR {float(row.get('atr14',row.get('atr',0))):.2f} where available")
            st.write(f"**Reward/Risk to T1:** {float(row.get('reward_risk_T1',0)):.2f}R")
            warnings=row.get('quality_warnings',[])
            if isinstance(warnings,list) and warnings: st.warning('Quality warnings: '+ ' | '.join(warnings))
            elif isinstance(warnings,str) and warnings: st.warning('Quality warnings: '+warnings)
            else: st.success('No extension/overbought/risk-distance warnings from the scanner checks. This is not confirmation.')
            st.write(f"**Planned risk per share:** INR {float(row['risk_per_share']):.2f} | **Quantity:** {int(row['suggested_qty'])}")
            st.caption("These checks describe the scanner's indicator confluence; they are not a forecast or guarantee. Trend fields and indicators reflect the latest available daily data.")
    st.download_button("Download Position Plans CSV",view.to_csv(index=False).encode("utf-8"),"TraderPrp_Position_Plans.csv","text/csv",use_container_width=True)
else:
    st.info("No qualifying candidates yet. Scan additional batches.")
if progress and progress.get("records"):
    status_df=pd.DataFrame([{k:v for k,v in rec.items() if k!="result"} for rec in progress["records"].values()])
    if not status_df.empty:
        with st.expander("Stock scan status"):
            st.dataframe(status_df,use_container_width=True,hide_index=True)
            st.download_button("Download scan status CSV",status_df.to_csv(index=False).encode("utf-8"),"TraderPrp_Scan_Status.csv","text/csv")


st.caption("Daily candles for swing/momentum screening, not live intraday signals. Risk estimates exclude brokerage, slippage, taxes and gap risk. Scores are not probabilities or financial advice.")

st.subheader("Paper Signal Accountability")
st.caption("Record the current scanner snapshot as an observation. This does not place an order; each record is a timestamped research snapshot.")
if candidates is not None and not candidates.empty:
    journal_choice=st.selectbox("Journal candidate",candidates["symbol"].astype(str).tolist(),key="journal_candidate")
    journal_row=candidates[candidates["symbol"].astype(str)==journal_choice].iloc[0]
    if st.button("Record Selected Candidate Snapshot",key="record_paper_snapshot"):
        snapshot=journal_row.to_dict()
        snapshot.update({"market_regime":regime.get("regime","UNKNOWN"),"capital":capital,"risk_budget":risk_budget,"source":"daily-bar scanner snapshot"})
        ok,journal=record_signal(snapshot)
        if ok: st.success("Snapshot added to the local paper journal.")
        else: st.info("Snapshot was already recorded.")
journal=load_journal()
if journal:
    st.metric("Journal snapshots",len(journal))
    jdf=pd.DataFrame(journal)
    st.dataframe(jdf,use_container_width=True,hide_index=True)
    st.download_button("Download Paper Journal JSON",json.dumps(journal,ensure_ascii=False,indent=2,default=str),"TraderPrp_Paper_Journal.json","application/json")
else: st.info("No snapshots recorded yet.")
st.warning("Journal currently uses app-local JSON storage. Streamlit Cloud restarts/redeployments may erase or reset this file; use the download export as a backup until persistent storage is configured.")
