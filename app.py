"""TraderPrp - fresh single-file build (phase 1: working app shell).
Pages read data/latest_snapshot.json. Without it every page says "no data" - nothing is invented."""
import html
import json
import os
import re
import tempfile
import uuid
from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st

st.set_page_config(page_title="TraderPrp | Trading Intelligence", page_icon="📈", layout="wide", initial_sidebar_state="expanded")

# ============================================================ storage
DATA_DIR = Path(os.environ.get("TRADERPRP_DATA", Path(__file__).resolve().parent / "data"))
DEFAULT_WATCHLIST = []
SNAPSHOT_KEYS = {"scan_date", "source", "data_type", "last_updated"}
_SUFFIX = re.compile(r"(\.(NS|BO|NSE|BSE))+$")
DISCLAIMER = "Decision-support only. Not investment advice. No returns are guaranteed."


def normalize_symbol(raw):
    """'axisbank.ns.ns' -> 'AXISBANK'. Returns '' when invalid."""
    s = _SUFFIX.sub("", (raw or "").strip().upper().replace(" ", ""))
    return s if re.fullmatch(r"[A-Z0-9&\-]{1,20}", s) else ""


def _read(name, default):
    try:
        return json.loads((DATA_DIR / name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _write(name, obj):
    """Atomic save. Returns False instead of crashing if the disk is read-only."""
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=DATA_DIR, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(obj, f, indent=2)
        os.replace(tmp, DATA_DIR / name)
        return True
    except OSError:
        return False


def refresh_scanner_checkpoint():
    """Force the next dashboard read to fetch the newest published checkpoint."""
    try:
        import scanner_engine
        scanner_engine._REMOTE_PROGRESS_CACHE = {"expires": 0.0, "payload": None}
    except Exception:
        pass


def load_snapshot():
    """Read only a verified remote NSE+BSE checkpoint; never revive a stale local snapshot."""
    try:
        from snapshot_adapter import load_official_snapshot
        snap = load_official_snapshot()
        if isinstance(snap, dict) and SNAPSHOT_KEYS <= snap.keys():
            return snap
    except Exception:
        pass
    # A local snapshot can survive across app restarts and silently preserve old
    # recommendations when the remote scanner checkpoint is unavailable.
    # Fail closed instead of presenting that file as current market data.
    return None


def get_watchlist():
    wl = _read("watchlist.json", None)
    return wl if isinstance(wl, list) else list(DEFAULT_WATCHLIST)


def add_watch(raw):
    sym = normalize_symbol(raw)
    if not sym:
        return False, "Enter a valid symbol, for example FORTIS"
    wl = get_watchlist()
    if sym in wl:
        return False, f"{sym} is already on the watchlist"
    return (True, f"{sym} added") if _write("watchlist.json", wl + [sym]) else (False, "Could not save")


def remove_watch(sym):
    _write("watchlist.json", [s for s in get_watchlist() if s != sym])


def get_trades():
    try:
        from trade_monitor_store import load_saved_trades
        rows = load_saved_trades()
        return rows if isinstance(rows, list) else []
    except Exception:
        return []


def _legacy_trade(row):
    """Convert the original app-local trade format to the shared monitor schema."""
    if not isinstance(row, dict):
        return None
    try:
        entry = float(row["entry"])
        sl = float(row.get("stop_loss", row.get("sl")))
        t1 = float(row.get("target1", row.get("t1")))
        t2 = float(row.get("target2", row.get("t2")))
        t3 = float(row.get("target3", row.get("t3")))
        qty = max(1, int(row.get("quantity", row.get("qty", 1))))
        if not (entry > sl > 0 and t1 > entry and t2 >= t1 and t3 >= t2):
            return None
        return {
            "id": str(row.get("id") or uuid.uuid4().hex[:8]),
            "symbol": normalize_symbol(row.get("symbol", "")),
            "exchange": row.get("exchange", "NSE"),
            "entry": entry, "stop_loss": sl, "target1": t1, "target2": t2, "target3": t3,
            "ltp": float(row.get("ltp", entry)), "quantity": qty,
            "source": row.get("source", "Legacy dashboard"),
            "status": row.get("status", "IN TRADE"),
            "opened": row.get("opened", date.today().isoformat()),
        }
    except (KeyError, TypeError, ValueError):
        return None


def _save_shared_trades(rows):
    from trade_monitor_store import save_trade_rows
    save_trade_rows(rows)


def _migrate_legacy_trades():
    """One-time best-effort import; preserve the original file as a backup."""
    legacy = _read("trades.json", [])
    if not isinstance(legacy, list) or not legacy:
        return
    current = get_trades()
    known = {(t.get("symbol"), float(t.get("entry", 0))) for t in current if isinstance(t, dict)}
    added = []
    for item in legacy:
        converted = _legacy_trade(item)
        if converted and converted["symbol"] and (converted["symbol"], converted["entry"]) not in known:
            added.append(converted)
            known.add((converted["symbol"], converted["entry"]))
    if added:
        _save_shared_trades(added + current)
        _write("trades_legacy_migrated.json", legacy)



def validate_trade(symbol, entry, qty, sl, t1, t2, t3):
    errs = []
    if not normalize_symbol(symbol):
        errs.append("Symbol is invalid")
    if entry <= 0 or qty < 1:
        errs.append("Entry must be above 0 and quantity at least 1")
    if not 0 < sl < entry:
        errs.append("Stop-loss must be above 0 and below entry")
    if not entry < t1 <= t2 <= t3:
        errs.append("Targets must rise: entry < T1 <= T2 <= T3")
    return errs


def add_trade(symbol, entry, qty, sl, t1, t2, t3):
    errs = validate_trade(symbol, entry, qty, sl, t1, t2, t3)
    if errs:
        return False, "; ".join(errs)
    sym = normalize_symbol(symbol)
    rows = get_trades()
    if any(t.get("symbol") == sym and float(t.get("entry", 0)) == float(entry) for t in rows):
        return False, f"{sym} at this entry is already in the shared monitor"
    try:
        from trade_management import update_trade_status
        status = update_trade_status(float(entry), float(sl), [float(t1), float(t2), float(t3)],
                                     float(entry), remaining_qty=int(qty))
        trade = dict(id=uuid.uuid4().hex[:8], symbol=sym, exchange="NSE",
                     entry=float(entry), stop_loss=float(sl), target1=float(t1),
                     target2=float(t2), target3=float(t3), ltp=float(entry),
                     quantity=int(qty), source="TraderPrp dashboard",
                     opened=date.today().isoformat(), **status)
        _save_shared_trades([trade] + rows)
        return True, f"{sym} added to the shared paper-trade monitor"
    except Exception as exc:
        return False, f"Could not save the trade: {exc}"



def remove_trade(trade_id):
    _save_shared_trades([t for t in get_trades() if str(t.get("id")) != str(trade_id)])


def _int(v):
    try:
        return max(int(v), 0)
    except (TypeError, ValueError):
        return 0


def gate_check(snap):
    """Allow picks from successful records; full-universe completion is not required."""
    c = (snap or {}).get("coverage", {}) or {}
    uni = _int(c.get("Universe"))
    nse = _int(c.get("NSE stocks"))
    bse = _int(c.get("BSE stocks"))
    ok = _int(c.get("Analysed"))
    failed = _int(c.get("Failed"))
    pending = _int(c.get("Pending"))
    done = ok + failed
    candidates = sum(len((snap or {}).get(key, []) or []) for key in ("intraday", "swing", "recommendations"))
    reasons = []
    fresh = False
    if snap is None:
        reasons.append("No verified official exchange scanner checkpoint is available.")
    else:
        try:
            from datetime import datetime
            from zoneinfo import ZoneInfo
            from trade_plan_helpers import _is_latest_completed_session
            today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
            fresh = bool(_is_latest_completed_session(snap.get("scan_date"), today))
            if not fresh:
                reasons.append("The available scan is not from the latest completed trading session.")
        except Exception:
            reasons.append("Could not verify the market-session date.")
        if not candidates:
            reasons.append("No qualifying candidates are available in the saved scan.")
    # Failed or pending symbols reduce coverage, but must never hide valid results
    # from stocks that were successfully analysed.
    ready = bool(snap is not None and fresh and candidates)
    return dict(ready=ready, fresh=fresh, reasons=reasons, universe=uni, analysed=ok,
                failed=failed, pending=pending, done=done,
                progress=(done / uni if uni else 0.0), candidates=candidates)


# ============================================================ UI helpers
CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;700&display=swap');
:root{--bg:#0a1018;--panel:#111a26;--line:#223044;--txt:#e4eaf1;--mut:#8696ab;--up:#2fbf71;--dn:#ef5b5b;--wait:#e0a93b;--info:#5eb1ef}
html,body,[class*="st-"],.stApp{font-family:'Manrope',system-ui,-apple-system,'Segoe UI',Roboto,sans-serif}
.stApp,[data-testid="stHeader"],[data-testid="stSidebar"]{background:var(--bg);color:var(--txt)}
.stApp h1,.stApp h2,.stApp h3,.stApp p,.stApp label,.stApp li{color:var(--txt)}
input,textarea,[data-baseweb="select"]>div{background:var(--panel)!important;color:var(--txt)!important}
.block-container{padding:.9rem .85rem 4rem;max-width:880px}
h1{font-size:1.4rem!important;font-weight:700!important;padding:.2rem 0 0!important}
h2,h3{font-size:1.02rem!important;font-weight:700!important}
[data-testid="stCaptionContainer"]{color:var(--mut)}
.tp-bar{display:flex;gap:.6rem;align-items:center;flex-wrap:wrap;margin:.3rem 0 .9rem;padding:.55rem .7rem;
  background:var(--panel);border-left:3px solid var(--wait);border-radius:2px 8px 8px 2px;font-size:.82rem;color:var(--mut)}
.tp-bar.up{border-left-color:var(--up)}.tp-bar.info{border-left-color:var(--info)}.tp-bar b{color:var(--txt);font-weight:600}
.tp-chip{display:inline-block;padding:.12rem .55rem;border-radius:999px;font-size:.72rem;font-weight:700;border:1px solid;white-space:nowrap}
.tp-up{color:var(--up);border-color:#1d5a3a;background:#0c2a1c}.tp-dn{color:var(--dn);border-color:#6a2a2a;background:#2a1213}
.tp-wait{color:var(--wait);border-color:#5e4a1c;background:#271f0d}.tp-info{color:var(--info);border-color:#25507a;background:#0e2236}
.tp-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:1px;background:var(--line);border:1px solid var(--line);border-radius:8px;overflow:hidden;margin:.4rem 0 1rem}
@media(min-width:700px){.tp-grid{grid-template-columns:repeat(3,minmax(0,1fr))}}
.tp-cell{background:var(--panel);padding:.6rem .75rem}
.tp-k{color:var(--mut);font-size:.74rem}.tp-v{font-size:1.15rem;font-weight:700;color:var(--txt)}
a[data-testid="stPageLink-NavLink"]{background:var(--panel);border:1px solid var(--line);border-radius:6px;min-height:48px;padding:.55rem .75rem}
.stButton>button,.stFormSubmitButton>button{min-height:44px;border-radius:6px}

/* TraderPrp futuristic terminal layer */
:root{
 --bg:#070b14;--panel:#0d1524;--panel2:#111d30;--line:#1c2d46;
 --txt:#eaf2ff;--mut:#8ea3bd;--up:#35e0a1;--dn:#ff647c;--wait:#ffc766;--info:#58c7ff;
 --accent:#36b8ff;--accent2:#8b7cff;--glow:rgba(54,184,255,.18)
}
html,body,[class*="st-"],.stApp{font-family:Inter,ui-sans-serif,system-ui,-apple-system,'Segoe UI',sans-serif;letter-spacing:.01em}
.stApp{
 background:
 radial-gradient(ellipse at 12% -10%,rgba(44,128,255,.16),transparent 36%),
 radial-gradient(ellipse at 92% 2%,rgba(139,124,255,.11),transparent 32%),
 linear-gradient(180deg,#070b14 0%,#09111e 55%,#070b14 100%);
 color:var(--txt)
}
[data-testid="stAppViewContainer"]{background:transparent}
[data-testid="stHeader"]{background:rgba(7,11,20,.72);backdrop-filter:blur(14px)}
[data-testid="stSidebar"]{
 background:linear-gradient(180deg,rgba(12,21,36,.98),rgba(8,14,25,.98));
 border-right:1px solid rgba(83,151,218,.18)
}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p{color:#a9bdd6}
.block-container{max-width:1480px;padding:1.6rem clamp(1rem,3vw,2.8rem) 4rem}
.stApp h1{font-size:clamp(1.8rem,3vw,2.65rem)!important;letter-spacing:-.045em!important;
 background:linear-gradient(100deg,#f4f8ff 10%,#8bdcff 56%,#a99cff 100%);
 -webkit-background-clip:text;background-clip:text;color:transparent!important;
 font-weight:800!important;padding:.25rem 0 .45rem!important}
.stApp h2{font-size:1.25rem!important;letter-spacing:-.025em;font-weight:750!important;margin-top:1.4rem}
.stApp h3{font-size:1.02rem!important;font-weight:700!important}
.stApp p,.stApp label,.stApp li{color:var(--txt)}
[data-testid="stCaptionContainer"],.stCaption{color:var(--mut)!important}
hr{border-color:rgba(95,145,197,.18)!important}
div[data-testid="stMetric"]{
 background:linear-gradient(145deg,rgba(17,31,51,.94),rgba(10,19,33,.94));
 border:1px solid rgba(94,153,210,.2);border-radius:14px;padding:15px 17px;
 box-shadow:0 8px 28px rgba(0,0,0,.18);transition:transform .18s ease,border-color .18s ease
}
div[data-testid="stMetric"]:hover{transform:translateY(-2px);border-color:rgba(54,184,255,.48)}
div[data-testid="stMetricLabel"]{color:#91a8c4!important;font-size:.78rem!important}
div[data-testid="stMetricValue"]{color:#f2f7ff!important;font-weight:800;letter-spacing:-.035em}
div[data-testid="stMetricDelta"]{font-size:.78rem}
div[data-testid="stDataFrame"],div[data-testid="stTable"]{
 border:1px solid rgba(94,153,210,.2);border-radius:12px;overflow:hidden;
 box-shadow:0 10px 30px rgba(0,0,0,.16)
}
[data-testid="stDataFrame"] [role="grid"]{background:#0b1422}
.stButton>button,.stFormSubmitButton>button,.stDownloadButton>button{
 min-height:44px;border-radius:10px;border:1px solid rgba(83,183,255,.35);
 background:linear-gradient(110deg,rgba(22,94,151,.92),rgba(67,72,151,.92));
 color:#f5fbff;font-weight:700;box-shadow:0 5px 18px rgba(25,113,190,.15);
 transition:transform .16s ease,box-shadow .16s ease,border-color .16s ease
}
.stButton>button:hover,.stFormSubmitButton>button:hover,.stDownloadButton>button:hover{
 border-color:#76d5ff;box-shadow:0 7px 24px rgba(39,164,255,.24);transform:translateY(-1px);color:white
}
.stButton>button:focus,.stFormSubmitButton>button:focus{box-shadow:0 0 0 2px #07101d,0 0 0 4px #42bfff}
input,textarea,[data-baseweb="select"]>div,[data-testid="stNumberInput"] input{
 background:#0c1727!important;color:var(--txt)!important;border-color:#29415f!important;border-radius:9px!important
}
[data-baseweb="select"]>div:focus-within,input:focus,textarea:focus{
 border-color:#49bfff!important;box-shadow:0 0 0 1px rgba(73,191,255,.3)!important
}
[data-testid="stExpander"]{
 background:linear-gradient(145deg,rgba(14,25,42,.92),rgba(10,18,31,.92));
 border:1px solid rgba(94,153,210,.2);border-radius:12px;overflow:hidden
}
[data-testid="stAlert"]{border-radius:11px;border:1px solid rgba(94,153,210,.18)}
[data-testid="stProgressBar"]>div>div{background:linear-gradient(90deg,#2ab8ff,#8b7cff)}
a[data-testid="stPageLink-NavLink"]{
 display:flex;align-items:center;min-height:50px;padding:.7rem .9rem;
 background:linear-gradient(120deg,rgba(16,31,51,.95),rgba(11,20,35,.95));
 border:1px solid rgba(94,153,210,.2);border-radius:11px;
 transition:all .18s ease
}
a[data-testid="stPageLink-NavLink"]:hover{border-color:#45bfff;background:#10243b;transform:translateY(-1px)}
.tp-bar{background:linear-gradient(100deg,rgba(17,31,51,.96),rgba(11,21,36,.96));
 border:1px solid rgba(94,153,210,.2);border-left:3px solid var(--wait);
 border-radius:11px;padding:.75rem .95rem;box-shadow:0 6px 22px rgba(0,0,0,.12)}
.tp-bar.up{border-left-color:var(--up)}.tp-bar.info{border-left-color:var(--info)}
.tp-chip{padding:.2rem .62rem;border-radius:999px;letter-spacing:.045em;text-transform:uppercase;font-size:.66rem}
.tp-up{color:#57efb6;border-color:rgba(53,224,161,.35);background:rgba(14,75,56,.35)}
.tp-dn{color:#ff8295;border-color:rgba(255,100,124,.35);background:rgba(92,25,43,.3)}
.tp-wait{color:#ffd17c;border-color:rgba(255,199,102,.35);background:rgba(95,66,20,.3)}
.tp-info{color:#80d9ff;border-color:rgba(88,199,255,.35);background:rgba(16,65,100,.35)}
.tp-grid{gap:8px;background:transparent;border:0;overflow:visible}
.tp-cell{background:linear-gradient(145deg,rgba(17,31,51,.96),rgba(10,19,33,.96));
 border:1px solid rgba(94,153,210,.2);border-radius:12px;padding:.85rem 1rem;
 box-shadow:0 6px 20px rgba(0,0,0,.14)}
.tp-k{font-size:.7rem;text-transform:uppercase;letter-spacing:.075em;color:#8ea8c6}
.tp-v{font-size:1.28rem;letter-spacing:-.025em;font-weight:800}
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"]{margin:.18rem 0}
@media(max-width:700px){
 .block-container{padding:.9rem .8rem 3rem}
 .stApp h1{font-size:1.7rem!important}
 .tp-grid{grid-template-columns:repeat(2,minmax(0,1fr))}
 div[data-testid="stMetric"]{padding:11px 12px}
 div[data-testid="stMetricValue"]{font-size:1.35rem}
}


/* Radar-inspired light dashboard skin */
:root{--bg:#faf9f6;--panel:#ffffff;--line:#e7e6e2;--txt:#1c2030;--mut:#74798a;--up:#16805a;--dn:#c94d58;--wait:#a97818;--info:#7651db}
.stApp{background:var(--bg)!important;color:var(--txt)!important}
[data-testid="stAppViewContainer"],[data-testid="stHeader"]{background:var(--bg)!important}
[data-testid="stSidebar"]{background:#fff!important;border-right:1px solid var(--line)!important}
[data-testid="stSidebar"] *{color:#34394a!important}
.stApp h1,.stApp h2,.stApp h3,.stApp p,.stApp label,.stApp li{color:var(--txt)!important}
.stApp h1{-webkit-text-fill-color:var(--txt)!important;background:none!important;font-size:clamp(1.8rem,3vw,2.5rem)!important;letter-spacing:-.045em!important}
.stApp h2{font-size:1.08rem!important}
[data-testid="stCaptionContainer"],.stCaption{color:var(--mut)!important}
div[data-testid="stMetric"]{background:#fff!important;border:1px solid var(--line)!important;border-radius:13px!important;box-shadow:none!important;padding:15px 17px!important}
div[data-testid="stMetric"]:nth-child(1){background:#fff5cc!important}
div[data-testid="stMetricLabel"]{color:#686d7b!important}
div[data-testid="stMetricValue"]{color:var(--txt)!important}
[data-testid="stDataFrame"],[data-testid="stTable"],[data-testid="stExpander"]{background:#fff!important;border:1px solid var(--line)!important;border-radius:13px!important;box-shadow:none!important}
[data-testid="stDataFrame"] [role="grid"]{background:#fff!important}
.stButton>button,.stFormSubmitButton>button,.stDownloadButton>button{background:#f0ebff!important;color:#5636b8!important;border:1px solid #e1d8ff!important;box-shadow:none!important}
input,textarea,[data-baseweb="select"]>div,[data-testid="stNumberInput"] input{background:#fff!important;color:var(--txt)!important;border-color:var(--line)!important}
.tp-bar,.tp-cell{background:#fff!important;border-color:var(--line)!important;box-shadow:none!important}
.tp-up{color:#16805a!important;background:#e6f5ed!important;border-color:#c6e8d5!important}
.tp-dn{color:#c94d58!important;background:#fff0f1!important;border-color:#f2d2d5!important}
.tp-wait{color:#8b6518!important;background:#fff7e5!important;border-color:#f0dfb7!important}
.tp-info{color:#6545c2!important;background:#f0ebff!important;border-color:#ded4ff!important}
.radar-marketline{display:flex;gap:10px 22px;flex-wrap:wrap;margin:.6rem 0 1.1rem;padding:13px 15px;background:#fff;border:1px solid var(--line);border-radius:12px;color:var(--mut);font-size:.82rem}
.radar-marketline b{color:var(--txt);margin-left:5px}.radar-muted{color:var(--mut)}
[data-baseweb="tab-list"]{gap:8px;border-bottom:1px solid var(--line)}
[data-baseweb="tab"]{color:#666b7a!important;font-weight:650!important}
[data-baseweb="tab"][aria-selected="true"]{color:#7651db!important;border-bottom-color:#7651db!important}
@media(max-width:700px){.block-container{padding:1rem .8rem 3rem!important}div[data-testid="stMetric"]{padding:11px 12px!important}}


/* =========================================================
   TraderPrp unified exchange dashboard theme
   Applied globally to Home and every multipage view.
   ========================================================= */
:root{
 --bg:#f8f8fa;--panel:#fff;--line:#e8e8ee;--txt:#20243a;--mut:#777d8d;
 --accent:#7652df;--accent-soft:#f0ecff;--up:#219879;--dn:#c84e62;
 --wait:#9b751d;--info:#5276b9;
}
html,body,.stApp,[data-testid="stAppViewContainer"]{
 background:#f8f8fa!important;color:var(--txt)!important;
 font-family:Manrope,Inter,system-ui,-apple-system,"Segoe UI",sans-serif!important;
}
[data-testid="stHeader"]{background:rgba(248,248,250,.94)!important;border-bottom:1px solid #eeeeF2}
[data-testid="stSidebar"]{
 background:#fff!important;border-right:1px solid #e9e9ef!important;
 box-shadow:2px 0 14px rgba(31,35,60,.025)
}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p{
 color:#777d8d!important;font-weight:600
}
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"]{
 background:transparent!important;border:0!important;border-radius:12px!important;
 min-height:43px!important;margin:3px 7px!important;padding:8px 12px!important;
 color:#555b6d!important;box-shadow:none!important;transform:none!important;
}
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"]:hover{
 background:#f5f2ff!important;color:#5d3bc7!important
}
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"][aria-current="page"],
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"][aria-current="true"]{
 background:#eee9ff!important;color:#5b3bc2!important;font-weight:750!important
}
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"] p{color:inherit!important}
.block-container{max-width:1540px!important;padding:1.25rem clamp(1rem,2.6vw,2.6rem) 3.5rem!important}
.stApp h1{
 color:#20243a!important;-webkit-text-fill-color:#20243a!important;
 background:none!important;font-size:clamp(1.75rem,2.6vw,2.55rem)!important;
 letter-spacing:-.045em!important;font-weight:800!important;line-height:1.14!important;
 padding:.15rem 0 .3rem!important
}
.stApp h2{color:#252a40!important;font-size:1.15rem!important;font-weight:750!important;letter-spacing:-.025em}
.stApp h3{color:#30354a!important;font-size:1rem!important;font-weight:700!important}
.stApp p,.stApp label,.stApp li{color:#30354a}
[data-testid="stCaptionContainer"],.stCaption{color:#858a99!important;font-size:.82rem!important}
hr{border-color:#e9e9ef!important}
div[data-testid="stMetric"]{
 min-height:104px;background:#f1edff!important;border:1px solid #e6e0ff!important;
 border-radius:14px!important;padding:15px 17px!important;box-shadow:none!important;
 transition:transform .15s ease,border-color .15s ease
}
div[data-testid="stMetric"]:hover{transform:translateY(-1px);border-color:#d3c7ff!important}
div[data-testid="stMetric"]:nth-of-type(2){background:#e9f7f2!important;border-color:#d8eee6!important}
div[data-testid="stMetric"]:nth-of-type(3){background:#eaf3ff!important;border-color:#dce9fa!important}
div[data-testid="stMetric"]:nth-of-type(4){background:#fff5e8!important;border-color:#f5e8d5!important}
div[data-testid="stMetricLabel"]{color:#555b6d!important;font-size:.78rem!important;font-weight:650!important}
div[data-testid="stMetricValue"]{color:#20243a!important;font-weight:800!important;letter-spacing:-.035em}
div[data-testid="stMetricDelta"]{font-size:.76rem!important}
[data-testid="stDataFrame"],[data-testid="stTable"]{
 background:#fff!important;border:1px solid #e9e9ef!important;border-radius:13px!important;
 overflow:hidden!important;box-shadow:0 2px 10px rgba(31,35,60,.025)!important
}
[data-testid="stDataFrame"] [role="grid"]{background:#fff!important}
[data-testid="stDataFrame"] [role="columnheader"]{background:#fafafd!important;color:#73798a!important}
[data-testid="stExpander"]{background:#fff!important;border:1px solid #e9e9ef!important;border-radius:12px!important}
[data-testid="stAlert"]{border-radius:12px!important;border:1px solid #e8e8ee!important}
.stButton>button,.stFormSubmitButton>button,.stDownloadButton>button{
 min-height:42px!important;border-radius:999px!important;background:#f0ecff!important;
 color:#5e40c2!important;border:1px solid #e2d9ff!important;box-shadow:none!important;
 font-weight:700!important;padding:0 1.1rem!important
}
.stButton>button:hover,.stFormSubmitButton>button:hover,.stDownloadButton>button:hover{
 background:#e6deff!important;border-color:#cfc0ff!important;color:#4f31b3!important
}
.stButton>button[kind="primary"],.stFormSubmitButton>button[kind="primary"]{
 background:#7652df!important;color:#fff!important;border-color:#7652df!important
}
input,textarea,[data-baseweb="select"]>div,[data-testid="stNumberInput"] input{
 background:#fff!important;color:#252a40!important;border:1px solid #e2e3ea!important;border-radius:9px!important
}
input:focus,textarea:focus,[data-baseweb="select"]>div:focus-within{
 border-color:#9c85ec!important;box-shadow:0 0 0 1px rgba(118,82,223,.12)!important
}
[data-baseweb="tab-list"]{
 gap:9px!important;border-bottom:0!important;padding:3px 0 10px!important;
}
[data-baseweb="tab"]{
 background:#fff!important;border:1px solid #ededf1!important;border-radius:999px!important;
 padding:7px 20px!important;color:#42485a!important;font-weight:700!important;
}
[data-baseweb="tab"][aria-selected="true"]{
 background:#7652df!important;color:#fff!important;border-color:#7652df!important
}
[data-baseweb="tab-highlight"]{display:none!important}
[data-testid="stRadio"] [role="radiogroup"]{gap:8px}
[data-testid="stRadio"] label{
 background:#fff;border:1px solid #e9e9ef;border-radius:999px;padding:5px 13px
}
[data-testid="stRadio"] label:has(input:checked){
 background:#7652df;border-color:#7652df;color:#fff
}
.tp-bar,.tp-cell{
 background:#fff!important;border-color:#e9e9ef!important;box-shadow:none!important;
 border-radius:12px!important;color:#777d8d!important
}
.tp-bar b,.tp-v{color:#20243a!important}
.tp-up{color:#16805a!important;background:#e7f6ef!important;border-color:#cdebdc!important}
.tp-dn{color:#b83f55!important;background:#fff0f2!important;border-color:#f3d6dc!important}
.tp-wait{color:#8b6518!important;background:#fff7e7!important;border-color:#f0e2c3!important}
.tp-info{color:#6245c1!important;background:#f1edff!important;border-color:#e1d9ff!important}
.tp-chip{font-size:.68rem!important;font-weight:700!important;letter-spacing:.015em!important}
.tp-grid{gap:9px!important;background:transparent!important;border:0!important}
.tp-cell{border:1px solid #e9e9ef!important;padding:.8rem .95rem!important}
.tp-k{color:#818697!important;font-size:.69rem!important;letter-spacing:.04em!important}
.tp-v{font-size:1.2rem!important}
.radar-marketline{background:#fff!important;border:1px solid #e9e9ef!important;border-radius:12px!important}
.radar-marketline b{color:#252a40!important}
[data-testid="stProgressBar"]>div>div{background:#7652df!important}
a{color:#6546c5}
@media(max-width:700px){
 .block-container{padding:.85rem .75rem 2.5rem!important}
 .stApp h1{font-size:1.65rem!important}
 div[data-testid="stMetric"]{min-height:88px;padding:10px 11px!important}
 div[data-testid="stMetricValue"]{font-size:1.25rem!important}
 [data-baseweb="tab"]{padding:7px 12px!important;font-size:.8rem!important}
 [data-testid="stDataFrame"]{font-size:.78rem!important}
}


/* TraderPrp production dark palette — final override for the actual app shell */
@import url('https://fonts.googleapis.com/css2?family=Material+Symbols+Rounded:opsz,wght,FILL,GRAD@20..48,400,0,0');
:root {
 --bg:#0b1220;--panel:#121d2e;--panel2:#18263a;--line:#2b3a50;
 --txt:#f1f5fb;--mut:#a9b7ca;--up:#48d6a0;--dn:#ff7b8d;--wait:#f5c66c;
 --info:#82b8ff;--accent:#9b8cff;--accent2:#c0b7ff;
 color-scheme:dark;
}
html,body,.stApp,[data-testid="stAppViewContainer"],[data-testid="stMain"],[data-testid="stMainBlockContainer"],.block-container {
 background:#0b1220!important;color:#e8eef7!important;color-scheme:dark!important;
}
[data-testid="stHeader"] {background:rgba(11,18,32,.96)!important;border-bottom:1px solid #26364b!important}
[data-testid="stSidebar"] {
 background:#101a2a!important;border-right:1px solid #2b3a50!important;
 box-shadow:8px 0 26px rgba(0,0,0,.24)!important;
}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p,
[data-testid="stSidebar"] label {color:#b8c5d8!important;font-weight:500!important}
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"] {
 background:transparent!important;color:#c3cede!important;border:1px solid transparent!important;
 border-radius:11px!important;font-weight:550!important;
}
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"] p {color:inherit!important}
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"]:hover {
 background:#202d45!important;color:#e8e2ff!important;border-color:#3d4770!important;
}
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"][aria-current="page"],
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"][aria-current="true"] {
 background:#29264a!important;color:#e0dbff!important;border-color:#6256a0!important;
}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] strong {color:#f1f5fb!important}
.stApp h1,.stApp h2,.stApp h3,.stApp h4,.stApp h5,.stApp h6,
[data-testid="stMarkdownContainer"] h1,[data-testid="stMarkdownContainer"] h2,[data-testid="stMarkdownContainer"] h3 {
 color:#f4f7fc!important;-webkit-text-fill-color:#f4f7fc!important;
}
.stApp p,.stApp label,.stApp li,.stApp span,.stApp small,
[data-testid="stMarkdownContainer"] p,[data-testid="stMarkdownContainer"] li {color:#d0d9e7}
[data-testid="stCaptionContainer"],[data-testid="stCaptionContainer"] p,.stCaption {color:#a9b7ca!important}
div[data-testid="stMetric"],[data-testid="metric-container"],
div[data-testid="stMetric"]:nth-child(n),div[data-testid="stMetric"]:nth-of-type(n) {
 background:#152237!important;background-image:none!important;
 border:1px solid #34445d!important;border-radius:14px!important;
 color:#f4f7fc!important;box-shadow:0 10px 28px rgba(0,0,0,.22)!important;
}
div[data-testid="stMetricLabel"],div[data-testid="stMetricLabel"] *,
div[data-testid="stMetricValue"],div[data-testid="stMetricValue"] *,
div[data-testid="stMetricDelta"] {color:#e8eef7!important}
[data-testid="stDataFrame"],[data-testid="stTable"],[data-testid="stExpander"] {
 background:#121d2e!important;background-image:none!important;border:1px solid #34445d!important;
 border-radius:13px!important;color:#e8eef7!important;
}
[data-testid="stDataFrame"] [role="grid"],[data-testid="stDataFrame"] [role="gridcell"] {
 background:#121d2e!important;color:#e0e8f3!important;
}
[data-testid="stDataFrame"] [role="columnheader"] {background:#1d2b40!important;color:#e6edf7!important}
[data-testid="stAlert"] {background:#17263a!important;border:1px solid #3a4c66!important;color:#e8eef7!important}
[data-testid="stAlert"] p,[data-testid="stAlert"] div {color:#e8eef7!important}
.stButton>button,.stFormSubmitButton>button,.stDownloadButton>button {
 background:#252449!important;color:#e6e0ff!important;border:1px solid #51488b!important;
}
.stButton>button:hover,.stFormSubmitButton>button:hover,.stDownloadButton>button:hover {
 background:#34305f!important;color:#fff!important;border-color:#8274d6!important;
}
.stButton>button[kind="primary"],.stFormSubmitButton>button[kind="primary"] {
 background:linear-gradient(110deg,#7868df,#526fc8)!important;color:#fff!important;border-color:#9386ef!important;
}
input,textarea,[data-baseweb="select"]>div,[data-testid="stNumberInput"] input,
[data-baseweb="input"]>div,[data-baseweb="textarea"] {
 background:#111d2e!important;color:#f1f5fb!important;border-color:#43536b!important;
}
input::placeholder,textarea::placeholder {color:#8f9eb3!important}
[data-baseweb="popover"],[data-baseweb="menu"],[role="listbox"],[role="option"] {
 background:#17243a!important;color:#eef3fa!important;
}
[data-baseweb="tab"] {background:#152237!important;border-color:#34445d!important;color:#c0ccdc!important}
[data-baseweb="tab"][aria-selected="true"] {background:#29264a!important;color:#e0dbff!important;border-color:#6256a0!important}
[data-testid="stRadio"] label,[data-testid="stCheckbox"] label {
 background:#152237!important;border-color:#34445d!important;color:#e0e8f3!important;
}
.tp-bar,.tp-cell,.radar-marketline {
 background:#152237!important;background-image:none!important;border-color:#34445d!important;color:#d0d9e7!important;
}
.tp-bar b,.radar-marketline b,.tp-v {color:#f4f7fc!important}
.tp-k {color:#a9b7ca!important}
.tp-up {color:#62e1b0!important;background:#12382f!important;border-color:#23664f!important}
.tp-dn {color:#ff9aa7!important;background:#3c202b!important;border-color:#75404d!important}
.tp-wait {color:#f5cf7d!important;background:#3b3020!important;border-color:#6e5930!important}
.tp-info {color:#9cc9ff!important;background:#1b3049!important;border-color:#365c86!important}
.tp-home-hero {background:linear-gradient(115deg,#152237,#1b2340 58%,#172d43)!important;border-color:#354563!important}
.tp-home-heading {color:#f5f7fc!important}.tp-home-copy {color:#c0ccdc!important}
a {color:#b8aaff!important}
[data-testid="stProgressBar"]>div {background:#27364b!important}
[data-testid="stProgressBar"]>div>div {background:linear-gradient(90deg,#8a78ed,#5b9be6)!important}
.material-symbols-rounded,.material-symbols-outlined,.material-icons,[data-testid="stIconMaterial"] {
 font-family:"Material Symbols Rounded","Material Icons",sans-serif!important;
 font-weight:normal!important;font-style:normal!important;font-size:24px!important;
 line-height:1!important;letter-spacing:normal!important;text-transform:none!important;
 display:inline-block!important;white-space:nowrap!important;word-wrap:normal!important;
 direction:ltr!important;font-feature-settings:"liga"!important;-webkit-font-feature-settings:"liga"!important;
 -webkit-font-smoothing:antialiased!important;
}
@media(max-width:700px) {
 .block-container,[data-testid="stMainBlockContainer"] {padding:.8rem .72rem 2.5rem!important}
 .stApp h1 {font-size:1.55rem!important;line-height:1.2!important}
 .stApp h2 {font-size:1.08rem!important}
 .stApp p,.stApp label,.stApp li {font-size:.92rem}
 div[data-testid="stMetric"] {min-height:84px!important;padding:10px 11px!important}
 div[data-testid="stMetricValue"] {font-size:1.18rem!important}
 [data-baseweb="tab-list"] {overflow-x:auto;flex-wrap:nowrap}
 [data-baseweb="tab"] {padding:7px 11px!important;font-size:.78rem!important;white-space:nowrap}
 [data-testid="stDataFrame"] {font-size:.76rem!important}
 .tp-grid {grid-template-columns:repeat(2,minmax(0,1fr))}
}
</style>
"""
DATA_TYPES = {"official_eod": ("Official end-of-day", "info"), "delayed": ("Delayed", "wait"),
              "live": ("Live", "up"), "historical": ("Historical", "wait")}
REGIME_KIND = {"STRONG BULLISH": "up", "BULLISH": "up", "MIXED": "wait", "BEARISH": "dn", "STRONG BEARISH": "dn"}
PAGES = {}  # filled in main(): key -> st.Page


def chip(text, kind="wait"):
    return f'<span class="tp-chip tp-{kind}">{html.escape(str(text))}</span>'


def stars(n):
    return "★" * n + "☆" * (5 - n) if isinstance(n, int) and 1 <= n <= 5 else "UNVERIFIED"


def stat_grid(items):
    cells = "".join(f'<div class="tp-cell"><div class="tp-k">{html.escape(str(k))}</div>'
                    f'<div class="tp-v">{html.escape(str(v))}</div></div>' for k, v in items)
    st.markdown(f'<div class="tp-grid">{cells}</div>', unsafe_allow_html=True)


def nav_link(key):
    page = PAGES.get(key)
    if page is not None:
        st.page_link(page, label=NAV_TITLES[key][0], icon=NAV_TITLES[key][1])


def _scanner_status_details(snap):
    """Return truthful session freshness and coverage from the verified checkpoint."""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    coverage = snap.get("coverage", {}) or {}
    total = _int(coverage.get("Universe"))
    analysed = _int(coverage.get("Analysed"))
    failed = _int(coverage.get("Failed"))
    pending = _int(coverage.get("Pending"))
    accounted = analysed + failed
    percent = (accounted / total * 100) if total else 0.0
    try:
        from trade_plan_helpers import _is_latest_completed_session
        today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
        latest = _is_latest_completed_session(snap.get("scan_date"), today)
        freshness = "LATEST COMPLETED SESSION" if latest else "PREVIOUS SESSION"
        freshness_kind = "up" if latest else "wait"
    except Exception:
        freshness, freshness_kind = "FRESHNESS UNVERIFIED", "wait"
    try:
        updated = datetime.fromisoformat(str(snap.get("last_updated", "")).replace("Z", "+00:00"))
        updated_text = updated.astimezone(ZoneInfo("Asia/Kolkata")).strftime("%d %b %Y, %I:%M %p IST")
    except (TypeError, ValueError):
        updated_text = "Timestamp unavailable"
    return {
        "freshness": freshness, "freshness_kind": freshness_kind,
        "updated_text": updated_text, "total": total, "analysed": analysed,
        "failed": failed, "pending": pending, "accounted": accounted,
        "percent": percent,
    }


def begin(title, sub=""):
    """Header + verified source, session freshness and scan coverage on every page."""
    st.title(title)
    if sub:
        st.caption(sub)
    action_cols = st.columns([1, 1])
    with action_cols[0]:
        if st.button("↻ Refresh scanner data", key="refresh_scanner_" + re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")):
            refresh_scanner_checkpoint()
            st.rerun()
    with action_cols[1]:
        if st.button("⚡ Get Latest Suggestions", type="primary", key="get_latest_suggestions_" + re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")):
            try:
                from latest_scan_request import request_latest_scan
                queued, message = request_latest_scan()
            except Exception as exc:
                queued, message = False, f"Could not request a fresh scan: {exc}"
            if queued:
                st.success(message)
                st.link_button("View scan progress in GitHub Actions", "https://github.com/draopradeep-coder/trading-scanner-agent/actions/workflows/background-scan.yml")
            else:
                st.error(message)
    st.caption("Get Latest Suggestions starts a new official NSE+BSE scan. Refresh scanner data only checks the latest published checkpoint.")
    snap = load_snapshot()
    if not isinstance(snap, dict) or snap.get("source") != "NSE+BSE official UDiFF bhavcopy" or snap.get("data_type") != "official_eod":
        st.markdown(f'<div class="tp-bar">{chip("UNVERIFIED / NO DATA")}<span>No verified official NSE+BSE checkpoint is available. '
                    f'Any saved local snapshot is not presented as current market data.</span></div>', unsafe_allow_html=True)
        return None

    details = _scanner_status_details(snap)
    st.markdown(
        f'<div class="tp-bar {details["freshness_kind"]}">{chip(details["freshness"], details["freshness_kind"])}'
        f'<span>Market session <b>{html.escape(str(snap.get("scan_date") or "Unavailable"))}</b></span>'
        f'<span>Source <b>NSE+BSE official UDiFF bhavcopy</b></span>'
        f'<span>Checkpoint updated <b>{html.escape(details["updated_text"])}</b></span></div>',
        unsafe_allow_html=True,
    )
    st.subheader("Scanner coverage")
    cols = st.columns(4)
    cols[0].metric("Analysed", f'{details["analysed"]:,}')
    cols[1].metric("Failed", f'{details["failed"]:,}')
    cols[2].metric("Pending", f'{details["pending"]:,}')
    cols[3].metric("Universe", f'{details["total"]:,}')
    st.progress(min(details["percent"] / 100, 1.0), text=f'{details["percent"]:.1f}% accounted for')
    if details["freshness"] == "PREVIOUS SESSION":
        st.warning("These are previous-session results. Wait for the next official NSE and BSE bhavcopy and completed scan before treating them as current.")
    elif details["freshness"] == "FRESHNESS UNVERIFIED":
        st.warning("The market session date could not be verified. Treat these results as stale until freshness can be confirmed.")
    if details["pending"] or details["failed"]:
        st.caption(f'{details["accounted"]:,} of {details["total"]:,} stocks accounted for; '
                   f'{details["failed"]:,} failed and {details["pending"]:,} remain pending. '
                   'Coverage is not complete.')
    elif details["total"] and details["accounted"] >= details["total"]:
        st.success("Full universe accounted for. Failed symbols remain excluded from recommendations.")
    return snap


def awaiting(what, columns=None):
    st.info(f"{what} will appear after the first validated scan. Nothing is shown until real data exists.")
    if columns:
        with st.expander("What this table will show"):
            st.caption(", ".join(columns))


def _top_trade_candidates(rows, limit=10):
    """Return up to ten distinct, fully-priced candidates ranked by setup quality."""
    def number(value):
        try:
            cleaned = str(value).strip().replace(",", "").replace("₹", "").replace("R", "").replace("x", "")
            return float(cleaned)
        except (TypeError, ValueError):
            return 0.0

    ranked = []
    seen = set()
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        symbol = str(row.get("Symbol") or row.get("symbol") or "").strip().upper()
        if not symbol or symbol in seen:
            continue
        entry = number(row.get("Entry ref"))
        stop = number(row.get("Stop-loss"))
        t1 = number(row.get("T1"))
        t2 = number(row.get("T2"))
        t3 = number(row.get("T3"))
        score = number(row.get("Score"))
        rating = number(row.get("Stars"))
        # Cash-equity long setups need complete, correctly ordered trade levels.
        if not (entry > stop > 0 and t1 > entry and t2 >= t1 and t3 >= t2):
            continue
        if score <= 0 or rating <= 0:
            continue
        risk_reward = number(row.get("Risk/reward"))
        seen.add(symbol)
        ranked.append((rating, score, risk_reward, row))
    ranked.sort(key=lambda item: (item[0], item[1], item[2]), reverse=True)
    return [item[3] for item in ranked[:max(1, int(limit))]]



def _budget_filter_buttons(rows, key_prefix):
    """Render cumulative price-cap buttons and filter by latest official daily close."""
    options = (("Under ₹500", 500.0, "max"), ("Under ₹1,000", 1000.0, "max"), ("Under ₹2,000", 2000.0, "max"), ("Above ₹2,000", 2000.0, "min"))
    state_key = f"{key_prefix}_budget_filter"
    selected = st.session_state.get(state_key)
    columns = st.columns(4)
    for column, (label, threshold, mode) in zip(columns, options):
        with column:
            if st.button(label, key=f"{key_prefix}_budget_{mode}_{int(threshold)}", type="primary" if selected == label else "secondary", use_container_width=True):
                st.session_state[state_key] = None if selected == label else label
                selected = st.session_state[state_key]
    if not selected:
        return list(rows or []), None
    selected_option = next((item for item in options if item[0] == selected), None)
    if selected_option is None:
        st.session_state[state_key] = None
        return list(rows or []), None
    label, threshold, mode = selected_option
    filtered = []
    for row in rows or []:
        try:
            price = float(str(row.get("Price", row.get("Current price", ""))).replace(",", "").replace("₹", "").strip())
        except (TypeError, ValueError):
            continue
        if (mode == "max" and price <= threshold) or (mode == "min" and price > threshold):
            filtered.append(row)
    return filtered, label

def _company_first_frame(rows, snap=None):
    """Resolve legacy numeric BSE codes from the snapshot and show names first."""
    frame = pd.DataFrame(rows).copy()
    if frame.empty:
        return frame

    def key(exchange, symbol):
        code = str(symbol or "").strip().upper().replace(",", "")
        if code.endswith(".0") and code[:-2].isdigit():
            code = code[:-2]
        return str(exchange or "").strip().upper(), code.removesuffix(".BO").removesuffix(".NS")

    universe_names = {}
    for item in (snap or {}).get("universe", []) or []:
        if not isinstance(item, dict):
            continue
        name = str(item.get("Company") or item.get("company_name") or item.get("Name") or "").strip()
        symbol = item.get("Symbol") or item.get("symbol")
        exchange = item.get("Exchange") or item.get("exchange")
        if name and name.lower() not in ("nan", "none", "null") and not name.isdigit():
            universe_names[key(exchange, symbol)] = name

    name_col = "Company" if "Company" in frame.columns else (
        "company_name" if "company_name" in frame.columns else "Company"
    )
    names = []
    for _, row in frame.iterrows():
        symbol = row.get("Symbol", row.get("symbol", ""))
        exchange = row.get("Exchange", row.get("exchange", ""))
        current = str(row.get(name_col, "") or "").strip()
        if (not current or current.isdigit() or current.lower() in ("nan", "none", "null")
                or current == str(symbol).strip()):
            current = universe_names.get(key(exchange, symbol), current)
        names.append(current or f"Name unavailable ({symbol})")
    frame[name_col] = names
    ordered = [name_col] + [column for column in frame.columns if column != name_col]
    return frame[ordered]


def _trade_table_frame(rows, snap=None):
    """Build the agreed compact, consistently ordered trade-plan table."""
    frame = _company_first_frame(rows, snap)
    aliases = {
        "Current price": "Price",
        "Entry": "Entry ref",
        "SL": "Stop-loss",
        "Star": "Stars",
        "Date Time": "Data time",
        "Trend": "Trend",
        "Breakout": "Breakout",
        "RSI": "RSI",
        "Selection": "Selection",
        "Change %": "Change %",
        "Previous close": "Previous close",
        "Above EMA 20": "Above EMA 20",
        "Above EMA 50": "Above EMA 50",
        "Volume ratio": "Volume ratio",
    }
    columns = [
        "Company", "Symbol", "Current price", "Entry", "T1", "T2", "T3", "SL",
        "Star", "Score", "Risk/reward", "Reason", "Risks", "Setup", "ATR",
        "Date Time", "Trend", "Breakout", "RSI", "Selection", "Change %",
        "Previous close", "Above EMA 20", "Above EMA 50", "Volume ratio",
    ]
    for display, source in aliases.items():
        if display not in frame.columns:
            frame[display] = frame[source] if source in frame.columns else "—"
    for column in columns:
        if column not in frame.columns:
            frame[column] = "—"
    # Display an explicit missing marker rather than silently dropping a field.
    return frame[columns].copy()


def _stock_option_label(row, snap=None):
    company = str(row.get("Company") or row.get("company_name") or "").strip()
    symbol = str(row.get("Symbol") or row.get("symbol") or "").strip()
    exchange = str(row.get("Exchange") or row.get("exchange") or "").strip()
    if (not company or company.isdigit() or company.lower() in ("nan", "none", "null")
            or company == symbol):
        match = _company_first_frame([row], snap)
        if not match.empty:
            company = str(match.iloc[0].get("Company") or match.iloc[0].get("company_name") or "").strip()
    if company and company.lower() not in ("nan", "none", "null") and not company.isdigit() and company != symbol:
        return f"{company} ({symbol}) · {exchange}" if exchange else f"{company} ({symbol})"
    return f"{symbol} · {exchange}" if exchange else symbol


def show_table(snap, key, what, columns):
    rows = snap.get(key) if snap else None
    if isinstance(rows, list) and rows:
        st.dataframe(_company_first_frame(rows, snap), hide_index=True, use_container_width=True)
    else:
        awaiting(what, columns)


def show_metrics(snap, key, what, labels):
    data = snap.get(key) if snap else None
    if isinstance(data, dict) and data:
        stat_grid([(l, data.get(l, "—")) for l in labels])
    else:
        awaiting(what, labels)


def coverage(snap):
    c = (snap or {}).get("coverage", {}) or {}
    stat_grid([(k, c.get(k, "—")) for k in ("Universe", "NSE stocks", "BSE stocks", "Analysed", "Failed", "Pending")])
    if snap and (c.get("Failed") or c.get("Pending")):
        st.markdown(chip("PARTIAL COVERAGE") + " Failed or pending stocks are not part of the results.",
                    unsafe_allow_html=True)


def gate(snap, what, compact=False):
    """Show available candidate rows even on partial scans; freshness controls actionability."""
    g = gate_check(snap)
    rows_available = any((snap or {}).get(key) for key in ("intraday", "swing", "recommendations"))
    if g["ready"]:
        note = f"{g['analysed']:,} successfully analysed"
        if g["failed"] or g["pending"]:
            note += f" · {g['failed']:,} failed and {g['pending']:,} pending excluded"
        st.markdown(f'<div class="tp-bar up">{chip("FRESH CANDIDATES", "up")}<span>{html.escape(note)}</span></div>',
                    unsafe_allow_html=True)
        return True
    if rows_available:
        st.markdown(f'<div class="tp-bar wait">{chip("STALE REFERENCE PICKS", "wait")}<span>{html.escape(what)} from the last available scan are shown for research only.</span></div>',
                    unsafe_allow_html=True)
        for reason in g["reasons"]:
            st.warning(reason)
        st.warning("Do not use these old reference prices for a new trade. Refresh the official scan before acting.")
        return True
    st.markdown(f'<div class="tp-bar">{chip("NO PICKS AVAILABLE")}<span>{html.escape(what)} will appear as soon as qualifying stocks have been analysed.</span></div>',
                unsafe_allow_html=True)
    if g["universe"]:
        st.progress(min(g["progress"], 1.0), text=f"{g['analysed']:,} analysed · {g['failed']:,} failed · {g['pending']:,} pending")
    if compact and g["reasons"]:
        st.caption(g["reasons"][0])
    else:
        for reason in g["reasons"]:
            st.markdown(f"- {reason}")
    nav_link("scanner")
    return False


def footer():
    st.caption(DISCLAIMER)


# ============================================================ pages
def home():
    """Radar-inspired dashboard, powered only by the verified TraderPrp snapshot."""
    snap = begin("Trade smarter, at a glance.", "NSE + BSE cash equities · Your watchlist, market ideas and market context.")
    if snap is None:
        st.info("The dashboard is waiting for a verified official NSE+BSE checkpoint. No sample prices or invented recommendations are displayed.")
        nav_link("scanner")
        footer()
        return

    g = gate_check(snap)
    coverage_data = snap.get("coverage", {}) or {}
    market = snap.get("market", {}) or {}
    breadth_data = snap.get("breadth", {}) or {}
    watchlist = get_watchlist()

    st.markdown(
        f'<div class="tp-bar {"up" if g["ready"] else "wait"}">'
        f'{chip("SCAN READY" if g["ready"] else "SCAN INCOMPLETE", "up" if g["ready"] else "wait")}'
        f'<span>Official EOD session <b>{html.escape(str(snap.get("scan_date", "Unavailable")))}</b></span>'
        f'<span>Data type <b>End-of-day · not live quotes</b></span></div>',
        unsafe_allow_html=True,
    )

    metrics = st.columns(4)
    metrics[0].metric("NSE + BSE universe", f'{_int(coverage_data.get("Universe")):,}')
    metrics[1].metric("Stocks analysed", f'{_int(coverage_data.get("Analysed")):,}')
    metrics[2].metric("Failed / excluded", f'{_int(coverage_data.get("Failed")):,}')
    metrics[3].metric("Pending", f'{_int(coverage_data.get("Pending")):,}')

    if market.get("regime"):
        st.markdown(
            chip(market["regime"], REGIME_KIND.get(market["regime"], "wait"))
            + f' <span class="radar-muted">{html.escape(str(market.get("why", "")))}</span>',
            unsafe_allow_html=True,
        )
    st.markdown(
        f'<div class="radar-marketline"><span>NIFTY 50 <b>{html.escape(str(market.get("nifty", "—")))}</b></span>'
        f'<span>BANK NIFTY <b>{html.escape(str(market.get("banknifty", "—")))}</b></span>'
        f'<span>Advance / decline <b>{html.escape(str(breadth_data.get("A/D ratio", "—")))}</b></span>'
        f'<span>Watchlist <b>{len(watchlist)} stocks</b></span></div>',
        unsafe_allow_html=True,
    )

    intraday_rows = snap.get("intraday", []) or []
    swing_rows = snap.get("swing", []) or []
    news_rows = snap.get("news", []) or []

    tab_intraday, tab_swing, tab_news = st.tabs(["Intraday", "Swing Trading", "Latest News"])
    with tab_intraday:
        st.subheader("Intraday watchlist")
        st.caption("Strongest candidates from the latest official daily scan. These are reference levels, not live intraday signals.")
        if not g["ready"]:
            st.warning("Intraday candidates remain locked until the full NSE+BSE scan is complete and current.")
        elif intraday_rows:
            st.dataframe(_company_first_frame(intraday_rows, snap), hide_index=True, use_container_width=True)
            st.page_link(PAGES["intraday"], label="Open full Intraday Trade Plan", icon="⚡")
        else:
            awaiting("Intraday candidates", ["Company", "Symbol", "Rating", "Entry reference", "Stop-loss", "Targets"])

    with tab_swing:
        st.subheader("Swing watchlist")
        st.caption("Multi-day candidates ranked from official end-of-day data.")
        if not g["ready"]:
            st.warning("Swing candidates remain locked until the full NSE+BSE scan is complete and current.")
        elif swing_rows:
            st.dataframe(_company_first_frame(swing_rows, snap), hide_index=True, use_container_width=True)
            st.page_link(PAGES["swing"], label="Open full Swing Trade Plan", icon="📈")
        else:
            awaiting("Swing candidates", ["Company", "Symbol", "Rating", "Entry reference", "Stop-loss", "Targets"])

    with tab_news:
        st.subheader("Latest News")
        if news_rows:
            for item in news_rows[:10]:
                if not isinstance(item, dict):
                    continue
                title = str(item.get("title") or item.get("headline") or "").strip()
                if title:
                    st.markdown(f"**{html.escape(title)}**")
                    st.caption(html.escape(str(item.get("source") or item.get("published_at") or "Source metadata unavailable")))
        else:
            st.info("A verified news provider is not connected yet. Current headlines are not fabricated or replaced with sample stories.")

    st.subheader("My saved watchlist")
    st.caption("Manually saved stocks for personal tracking. This is not today's scanner shortlist or an intraday trade recommendation.")
    if watchlist:
        st.markdown(" ".join(chip(symbol, "info") for symbol in watchlist), unsafe_allow_html=True)
    else:
        st.caption("No saved stocks yet. Add symbols from Manage saved watchlist; no default stocks are preloaded.")
    st.page_link(PAGES["watch"], label="Manage saved watchlist", icon="📌")

    st.subheader("Market snapshot")
    if breadth_data:
        stat_grid([
            ("Advancing", breadth_data.get("Advancing", "—")),
            ("Declining", breadth_data.get("Declining", "—")),
            ("Unchanged", breadth_data.get("Unchanged", "—")),
            ("Above EMA 20", breadth_data.get("Above EMA 20", "—")),
            ("Above EMA 50", breadth_data.get("Above EMA 50", "—")),
            ("Classification", breadth_data.get("Classification", "—")),
        ])
    else:
        st.caption("Market breadth is not present in this verified snapshot.")
    st.caption("Dashboard data is sourced from the saved official NSE+BSE end-of-day checkpoint. No broker connection or order execution.")
    footer()

def intraday():
    snap = begin("Intraday plan", "Candidates for the next session")
    if not gate(snap, "Intraday picks"):
        return
    if snap["data_type"] != "live":
        st.warning("No live feed. Candidates are a reference watchlist only, not entry signals.")
    st.markdown(" ".join([chip("WAITING FOR CONFIRMATION"), chip("ENTRY TRIGGERED", "up"), chip("ACTIVE TRADE", "info"),
                          chip("TARGET HIT", "up"), chip("STOP-LOSS HIT", "dn"), chip("SETUP INVALIDATED", "dn"),
                          chip("AVOID", "dn")]), unsafe_allow_html=True)
    st.caption("Confirmation needs live price, VWAP, opening range, volume and market direction.")
    all_rows = (snap or {}).get("intraday_budget_pool", (snap or {}).get("intraday", []))
    qualified_rows = _top_trade_candidates(all_rows, max(len(all_rows), 1))
    filtered_rows, budget_label = _budget_filter_buttons(qualified_rows, "intraday")
    rows = filtered_rows[:10]
    if budget_label:
        st.caption(f"{budget_label} · showing {len(rows)} of {len(filtered_rows)} matching intraday setups (maximum 10). Price means latest official daily close.")
    else:
        st.caption(f"All budgets · showing the top {len(rows)} of {len(qualified_rows)} intraday setups (maximum 10). Price means latest official daily close.")
    prior = (snap or {}).get("previous_session", {}) or {}
    if prior.get("scan_date"):
        st.caption(f"Compared with {prior['scan_date']}: Selection is NEW if the stock was not among the previous session's qualifying candidates, or RETAINED if it still qualifies. These labels do not force stock rotation.")
    if not rows:
        awaiting("Intraday reference candidates", ["Symbol", "Exchange", "Stars", "Score", "Entry ref", "Stop-loss", "Targets"])
        footer()
        return
    st.dataframe(_trade_table_frame(rows, snap), hide_index=True, use_container_width=True)
    symbols = [str(r["Symbol"]) for r in rows]
    labels = {str(r["Symbol"]): _stock_option_label(r, snap) for r in rows}
    pick = st.selectbox("Inspect intraday candidate", symbols, format_func=lambda code: labels.get(str(code), str(code)), key="intraday_pick")
    row = next(r for r in rows if str(r["Symbol"]) == str(pick))
    stat_grid([("Rating", stars(row.get("Stars"))), ("Score", row.get("Score")),
               ("Last daily close", row.get("Price")), ("Entry reference", row.get("Entry ref")),
               ("Stop-loss", row.get("Stop-loss")), ("T1", row.get("T1")),
               ("T2", row.get("T2")), ("T3", row.get("T3")),
               ("Risk / reward", row.get("Risk/reward"))])
    st.write(row.get("Reason", ""))
    st.warning(row.get("Risks", "Daily-bar reference only; confirm live VWAP, opening range and volume."))
    if st.button("Add candidate to paper Trade Monitor", key="add_intraday", disabled=not gate_check(snap)["ready"]):
        ok, msg = add_trade(pick, float(row["Entry ref"]), 1, float(row["Stop-loss"]),
                            float(row["T1"]), float(row["T2"]), float(row["T3"]))
        (st.success if ok else st.info)(msg)
    footer()


def swing():
    snap = begin("Swing plan", "Ranked multi-day setups from official end-of-day data")
    if not gate(snap, "Swing picks"):
        return
    all_rows = (snap or {}).get("swing_budget_pool", (snap or {}).get("swing", []))
    qualified_rows = _top_trade_candidates(all_rows, max(len(all_rows), 1))
    filtered_rows, budget_label = _budget_filter_buttons(qualified_rows, "swing")
    rows = filtered_rows[:10]
    if budget_label:
        st.caption(f"{budget_label} · showing {len(rows)} of {len(filtered_rows)} matching swing setups (maximum 10). Price means latest official daily close.")
    else:
        st.caption(f"All budgets · showing the top {len(rows)} of {len(qualified_rows)} intraday setups (maximum 10). Price means latest official daily close.")
    prior = (snap or {}).get("previous_session", {}) or {}
    if prior.get("scan_date"):
        st.caption(f"Compared with {prior['scan_date']}: Selection is NEW or RETAINED based on the previous session's qualifying candidates. Scores are recalculated from the latest official daily data.")
    if not rows:
        awaiting("Swing candidates", ["Symbol", "Stars", "Entry ref", "Stop-loss", "T1", "T2", "T3"])
        return
    df = pd.DataFrame(rows)
    st.dataframe(_trade_table_frame(rows, snap), hide_index=True, use_container_width=True)
    symbols = df["Symbol"].astype(str).tolist()
    labels = {str(r["Symbol"]): _stock_option_label(r) for r in rows}
    pick = st.selectbox("Inspect swing candidate", symbols, format_func=lambda code: labels.get(str(code), str(code)), key="swing_pick")
    row = next(r for r in rows if str(r.get("Symbol")) == pick)
    stat_grid([("Rating", stars(row.get("Stars"))), ("Score", row.get("Score")),
               ("Reference close", row.get("Price")), ("Entry reference", row.get("Entry ref")),
               ("Stop-loss", row.get("Stop-loss")), ("T1", row.get("T1")),
               ("T2", row.get("T2")), ("T3", row.get("T3")),
               ("Risk / reward", row.get("Risk/reward"))])
    st.write(row.get("Reason", ""))
    st.warning(row.get("Risks", "Daily-bar reference only; verify current price and liquidity."))
    if st.button("Add swing candidate to paper Trade Monitor", key="add_swing", disabled=not gate_check(snap)["ready"]):
        ok, msg = add_trade(pick, float(row["Entry ref"]), 1, float(row["Stop-loss"]),
                            float(row["T1"]), float(row["T2"]), float(row["T3"]))
        (st.success if ok else st.info)(msg)
    footer()

def recs():
    snap = begin("Recommendations", "Ranked NSE/BSE cash-equity setups from the latest validated scan")
    if not gate(snap, "Recommendations"):
        return
    with st.expander("Filters", expanded=True):
        a, b, d = st.columns(3)
        selected_stars = a.multiselect("Minimum rating pool", [5, 4, 3, 2, 1], default=[5, 4, 3])
        selected_exchanges = b.multiselect("Exchange", ["NSE", "BSE"], default=["NSE", "BSE"])
        min_score = d.slider("Minimum score", 0, 100, 40, 5)
    rows = (snap or {}).get("recommendations", [])
    prior = (snap or {}).get("previous_session", {}) or {}
    if prior.get("scan_date"):
        st.caption(f"Daily selection comparison: {prior.get('scan_date')} → {snap.get('scan_date')}. NEW = not on the previous qualifying list; RETAINED = still qualifies. Score change is shown in the table.")
    filtered = [r for r in rows if r.get("Stars") in selected_stars
                and r.get("Exchange") in selected_exchanges and _int(r.get("Score")) >= min_score]
    if not filtered:
        st.info("No recommendations match the selected filters.")
        return
    st.dataframe(_company_first_frame(filtered, snap), hide_index=True, use_container_width=True)
    labels = {str(r["Symbol"]): _stock_option_label(r, snap) for r in filtered}
    pick = st.selectbox("Inspect a stock", [str(r["Symbol"]) for r in filtered], format_func=lambda code: labels.get(str(code), str(code)), key="recommendation_pick")
    row = next(r for r in filtered if str(r["Symbol"]) == str(pick))
    stat_grid([("Rating", stars(row.get("Stars"))), ("Score", row.get("Score")),
               ("Reference close", row.get("Price")), ("Entry", row.get("Entry ref")),
               ("Stop-loss", row.get("Stop-loss")), ("T1", row.get("T1")),
               ("T2", row.get("T2")), ("T3", row.get("T3")),
               ("Risk / reward", row.get("Risk/reward"))])
    st.write(row.get("Reason", ""))
    st.warning(row.get("Risks", "Daily-bar reference only; verify current price and liquidity."))
    if st.button("Add to paper Trade Monitor", key="add_recommendation", disabled=not gate_check(snap)["ready"]):
        ok, msg = add_trade(pick, float(row["Entry ref"]), 1, float(row["Stop-loss"]),
                            float(row["T1"]), float(row["T2"]), float(row["T3"]))
        (st.success if ok else st.info)(msg)
    footer()

def monitor():
    begin("Trade monitor", "Shared paper-trade book. Update observed prices manually; no broker or live quote feed.")
    _migrate_legacy_trades()
    trades = [t for t in get_trades() if isinstance(t, dict) and
              {"symbol", "entry", "stop_loss", "target1", "target2", "target3", "quantity"} <= t.keys()]
    a, b = st.columns(2)
    a.download_button("Download trade backup", json.dumps(trades, indent=2).encode("utf-8"),
                      "TraderPrp_Trade_Monitor_Backup.json", "application/json", disabled=not trades)
    uploaded = b.file_uploader("Restore trade backup", type=["json"], key="trade_restore")
    if uploaded is not None and st.button("Validate and restore backup"):
        try:
            restored = json.load(uploaded)
            if not isinstance(restored, list):
                raise ValueError("Backup must contain a list of trades.")
            clean = []
            for item in restored:
                if not isinstance(item, dict):
                    raise ValueError("Each trade must be a JSON object.")
                converted = _legacy_trade(item)
                if not converted or not converted["symbol"]:
                    raise ValueError(f"Invalid trade record: {item.get('symbol', 'unknown')}")
                clean.append(converted)
            _save_shared_trades(clean)
            st.success(f"Restored {len(clean)} paper trades.")
            st.rerun()
        except Exception as exc:
            st.error(f"Restore failed: {exc}")
    if not trades:
        st.info("No paper trades yet. Add a candidate from Intraday, Swing or Recommendations.")
        footer()
        return
    df = pd.DataFrame(trades)
    df["Risk exposure"] = ((df["entry"] - df["stop_loss"]) * df["quantity"]).round(2)
    display = ["symbol", "exchange", "source", "entry", "ltp", "stop_loss", "target1",
               "target2", "target3", "quantity", "status", "targets_reached", "action_guidance", "Risk exposure"]
    st.dataframe(df[[x for x in display if x in df.columns]], hide_index=True)
    labels = [f"{t['symbol']} · {t.get('exchange', '')} · {t.get('id', i)}" for i, t in enumerate(trades)]
    chosen = st.selectbox("Select trade to update", labels)
    idx = labels.index(chosen)
    trade = trades[idx]
    ltp = st.number_input("Observed LTP (₹)", min_value=0.0,
                          value=float(trade.get("ltp", trade["entry"])), step=0.05, format="%.2f")
    if st.button("Update observed price and status"):
        if ltp <= 0:
            st.error("Enter a valid observed price.")
        else:
            try:
                from trade_management import update_trade_status
                status = update_trade_status(float(trade["entry"]), float(trade["stop_loss"]),
                    [float(trade["target1"]), float(trade["target2"]), float(trade["target3"])],
                    float(ltp), remaining_qty=int(trade["quantity"]),
                    previous_targets_reached=trade.get("targets_reached", []))
                trades[idx].update(status)
                trades[idx]["ltp"] = float(ltp)
                _save_shared_trades(trades)
                st.success(f"{trade['symbol']}: {status.get('status', 'updated')}")
                st.rerun()
            except Exception as exc:
                st.error(f"Could not update trade: {exc}")
    if st.button("Remove selected trade"):
        remove_trade(trade.get("id"))
        st.rerun()
    st.warning("Status uses only the LTP you enter; it cannot reconstruct intraday price sequencing, gaps, charges or fills. Cloud filesystem storage may reset on redeploy, so download backups regularly.")
    footer()
def watch():
    snap = begin("My saved watchlist", "Stocks you manually choose to track. Separate from fresh scanner picks and trade signals.")
    with st.form("add_watch", clear_on_submit=True):
        raw = st.text_input("Add symbol", placeholder="e.g. FORTIS")
        if st.form_submit_button("Add"):
            ok, msg = add_watch(raw)
            (st.success if ok else st.error)(msg)
    rated = {r.get("Symbol"): r for r in ((snap or {}).get("recommendations") or []) if isinstance(r, dict)}
    for sym in get_watchlist():
        a, b = st.columns([4, 1])
        r = rated.get(sym)
        a.markdown(f"**{html.escape(sym)}**  " + (chip(stars(r.get("Stars")), "info") if r else chip("NO ANALYSIS YET")),
                   unsafe_allow_html=True)
        if b.button("Remove", key=f"rm_{sym}"):
            remove_watch(sym)
            st.rerun()
    footer()


def breadth():
    snap = begin("Market breadth", "Does participation confirm the index trend?")
    show_metrics(snap, "breadth", "Market breadth",
                 ["Advancing", "Declining", "Unchanged", "A/D ratio", "Above EMA 20", "Above EMA 50", "Strong stocks",
                  "Weak stocks", "Stocks with valid data", "Classification"])
    footer()


def sectors():
    snap = begin("Sector rotation", "Leading, improving, weakening and lagging sectors")
    show_table(snap, "sectors", "Sector rotation", ["Sector", "Phase", "Relative strength", "Momentum", "Leading stocks"])
    footer()


def analyzer():
    snap = begin("Intraday analyzer", "Analyze completed intraday OHLCV bars; live feed is not connected")
    st.warning("Upload completed intraday bars. This is a historical/bar-based analysis, not a live alert or order instruction.")
    template = "Datetime,Open,High,Low,Close,Volume\\n"
    st.download_button("Download CSV template", template.encode(), "TraderPrp_Intraday_Template.csv", "text/csv")
    symbol = st.text_input("Cash-equity symbol", placeholder="RELIANCE").strip().upper()
    interval = st.selectbox("Bar interval", ["1 minute", "3 minutes", "5 minutes", "10 minutes", "15 minutes", "30 minutes"])
    uploaded = st.file_uploader("Upload completed-bar CSV", type=["csv"], key="app_intraday_csv")
    if uploaded is not None:
        try:
            from intraday_signal_engine import scan_intraday_bars
            bars = pd.read_csv(uploaded)
            bars.columns = [str(x).strip() for x in bars.columns]
            lookup = {x.lower(): x for x in bars.columns}
            time_col = next((lookup[x] for x in ("datetime", "timestamp", "date") if x in lookup), None)
            if not time_col:
                st.error("CSV needs a Datetime, Timestamp or Date column.")
                return
            bars = bars.rename(columns={time_col: "Datetime"})
            bars["Datetime"] = pd.to_datetime(bars["Datetime"], errors="coerce")
            bars = bars.dropna(subset=["Datetime"]).drop_duplicates("Datetime").sort_values("Datetime").set_index("Datetime")
            rename = {lookup[x.lower()]: x for x in ("Open", "High", "Low", "Close", "Volume") if x.lower() in lookup}
            bars = bars.rename(columns=rename)
            result = scan_intraday_bars(bars)
            if result.get("status") != "analyzed":
                st.error(result.get("reason", result.get("status", "Analysis unavailable")))
                return
            st.subheader(f"{symbol or 'Selected stock'} · {result['signal']}")
            stat_grid([("Score", f"{result['score']}/100"), ("Last close", f"₹{result['price']:.2f}"),
                       ("VWAP", f"₹{result['vwap']:.2f}"), ("EMA 9", f"₹{result['ema9']:.2f}"),
                       ("EMA 20", f"₹{result['ema20']:.2f}"), ("Volume ratio", f"{result['volume_ratio']:.2f}x"),
                       ("Reference SL", result.get("stop_loss")), ("T1", result.get("target1")),
                       ("T2", result.get("target2")), ("T3", result.get("target3"))])
            for warning in result.get("warnings", []):
                st.caption("Note: " + warning)
            st.download_button("Download analysis JSON", json.dumps({"symbol": symbol, "interval": interval, **result}, indent=2).encode(),
                               "TraderPrp_Intraday_Analysis.json", "application/json")
        except Exception as exc:
            st.error(f"CSV validation or analysis failed: {exc}")
    else:
        awaiting("Uploaded completed-bar analysis", ["VWAP", "EMA 9/20", "ATR", "Volume ratio", "Reference levels"])
    footer()

def nse_research():
    from nse_mcp_client import SERVERS, list_server_tools, call_server_tool

    begin("NSE MCP research", "Official NSE public data tools for informational and educational research only.")
    st.warning(
        "NSE states this service is not intended for real-time trading or investment advice. "
        "This research panel is deliberately isolated from TraderPrp's scanner ratings, entry levels and trade plans."
    )
    server_key = st.radio(
        "Data service",
        ["bhavcopy", "cmmkt"],
        format_func=lambda key: SERVERS[key]["label"],
        horizontal=True,
        key="nse_mcp_server",
    )
    st.caption(SERVERS[server_key]["freshness"])
    if st.button("Connect / refresh tool catalogue", type="primary"):
        try:
            st.session_state["nse_mcp_catalog_" + server_key] = list_server_tools(server_key)
            st.session_state["nse_mcp_catalog_error_" + server_key] = ""
        except Exception as exc:
            st.session_state["nse_mcp_catalog_error_" + server_key] = str(exc)[:500]
    catalog_key = "nse_mcp_catalog_" + server_key
    error_key = "nse_mcp_catalog_error_" + server_key
    if st.session_state.get(error_key):
        st.error("NSE connection failed: " + st.session_state[error_key])
    tools = st.session_state.get(catalog_key, [])
    if not tools:
        st.info("Connect to discover the current tools and their exact input schemas. NSE availability can vary.")
        footer()
        return
    st.success(f"Connected: {len(tools)} tools discovered from the selected official NSE endpoint.")
    names = [item["name"] for item in tools]
    chosen = st.selectbox("Read-only research tool", names, key="nse_mcp_tool_" + server_key)
    selected = next(item for item in tools if item["name"] == chosen)
    if selected.get("description"):
        st.caption(selected["description"])
    schema = selected.get("input_schema") or {}
    st.code(json.dumps(schema, indent=2, ensure_ascii=False), language="json")
    defaults = {
        ("bhavcopy", "get_market_breadth"): {"date": ""},
        ("bhavcopy", "get_top_movers"): {"date": "", "n": 10, "direction": "gain"},
        ("bhavcopy", "get_top_by_volume"): {"date": "", "n": 10, "sortBy": "volume"},
        ("cmmkt", "cm_get_stock_quote"): {"symbol": "RELIANCE"},
        ("cmmkt", "nse_get_market_movers"): {"indexName": "", "limit": 10},
    }
    default_args = defaults.get((server_key, chosen), {})
    args_text = st.text_area(
        "Arguments (JSON object)",
        value=json.dumps(default_args, indent=2),
        height=120,
        key="nse_mcp_args_" + server_key + "_" + chosen,
    )
    if st.button("Run research query", key="nse_mcp_run_" + server_key):
        try:
            arguments = json.loads(args_text or "{}")
            if not isinstance(arguments, dict):
                raise ValueError("Arguments must be a JSON object.")
            with st.spinner("Requesting data from official NSE MCP..."):
                response = call_server_tool(server_key, chosen, arguments)
            st.session_state["nse_mcp_last_result"] = response
            st.success("NSE returned a response.")
        except Exception as exc:
            st.error(f"Research request failed: {str(exc)[:600]}")
    result = st.session_state.get("nse_mcp_last_result")
    if result and result.get("tool") == chosen and result.get("server") == SERVERS[server_key]["label"]:
        st.caption("Retrieved at (UTC): " + result.get("retrieved_at_utc", "unknown"))
        data = result.get("data")
        if isinstance(data, (dict, list)):
            st.json(data)
        else:
            st.write(data)
        with st.expander("Raw NSE response"):
            st.code(result.get("raw_text", ""), language="text")
    st.caption("NSE MCP results are not merged into scanner scores or trade recommendations.")
    footer()


def backtest():
    snap = begin("Backtest", "Historical results after costs. Not a forecast.")
    show_metrics(snap, "backtest", "Backtest results",
                 ["Total trades", "Winning trades", "Losing trades", "Win rate", "Average profit", "Average loss",
                  "Profit factor", "Maximum drawdown", "Risk/reward"])
    footer()


def scanner():
    snap = begin("Scanner", "Coverage, failures and scan history")
    coverage(snap)
    show_table(snap, "failures", "Failed stocks and reasons", ["Symbol", "Exchange", "Reason", "Time"])
    show_table(snap, "history", "Scan history", ["Scan date", "Started", "Finished", "Analysed", "Failed", "Status"])
    footer()


def universe():
    snap = begin("Stock universe", "NSE and BSE cash-equity stocks")
    coverage(snap)
    show_table(snap, "universe", "Stock universe", ["Symbol", "Exchange", "Name", "Sector", "Status", "Last data date"])
    footer()


def excel():
    begin("Excel utility", "Optional. Preview a workbook. The scanner never uses it.")
    f = st.file_uploader("Workbook", type=["xlsx", "csv"])
    if f:
        try:
            df = pd.read_csv(f) if f.name.endswith(".csv") else pd.read_excel(f)
            st.dataframe(df.head(200))
        except Exception as e:  # any unreadable file: explain, never crash
            st.error(f"Could not read this file: {e}")
    footer()


# ============================================================ navigation
NAV = {
    "Picks": [("home", home, "Home", "🏠"), ("intraday", intraday, "Intraday plan", "⚡"),
              ("swing", swing, "Swing plan", "📈"), ("recs", recs, "Recommendations", "⭐")],
    "My trades": [("monitor", monitor, "Trade monitor", "🎯"), ("watch", watch, "Saved watchlist", "📌")],
    "Market": [("breadth", breadth, "Market breadth", "📊"), ("sectors", sectors, "Sector rotation", "🔄"),
               ("nse_research", nse_research, "NSE MCP research", "🌐"),
               ("analyzer", analyzer, "Intraday analyzer", "🔬"), ("backtest", backtest, "Backtest", "🧪")],
    "System": [("scanner", scanner, "Scanner", "📡"), ("universe", universe, "Stock universe", "📚"),
               ("excel", excel, "Excel utility", "📄")],
}
NAV_TITLES = {k: (t, i) for items in NAV.values() for k, _, t, i in items}


def main():
    st.markdown(CSS, unsafe_allow_html=True)
    pages = {}
    for section, items in NAV.items():
        pages[section] = []
        for key, fn, title, icon in items:
            PAGES[key] = st.Page(fn, title=title, icon=icon, default=(key == "home"))
            pages[section].append(PAGES[key])
    st.navigation(pages).run()


main()
