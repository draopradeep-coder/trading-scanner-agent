"""TraderPrp premium responsive dashboard theme shared by all Streamlit pages."""
import streamlit as st

THEME_CSS = r"""<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700;800&display=swap');
:root {
  --tp-bg:#f6f7fb; --tp-surface:#ffffff; --tp-surface-2:#fafaff;
  --tp-ink:#20243a; --tp-muted:#747b8d; --tp-line:#e8e9f0;
  --tp-accent:#7052d8; --tp-accent-dark:#5638bd; --tp-accent-soft:#f0edff;
  --tp-green:#16815f; --tp-green-bg:#eaf7f1; --tp-red:#c34d61; --tp-red-bg:#fff0f2;
  --tp-amber:#946b17; --tp-amber-bg:#fff7e7; --tp-blue:#426fae; --tp-blue-bg:#edf4ff;
  --tp-shadow:0 8px 24px rgba(35,39,65,.045);
}
html, body, .stApp, [data-testid="stAppViewContainer"] {
  background:var(--tp-bg)!important; color:var(--tp-ink)!important;
  font-family:"DM Sans",Inter,system-ui,-apple-system,"Segoe UI",sans-serif!important;
}
[data-testid="stHeader"] {background:rgba(246,247,251,.92)!important;backdrop-filter:blur(14px);border-bottom:1px solid rgba(232,233,240,.8)}
[data-testid="stMainBlockContainer"], .block-container {
  max-width:1580px!important; padding:1.15rem clamp(.85rem,2.5vw,2.4rem) 3.5rem!important;
}
[data-testid="stSidebar"] {
  background:#fff!important; border-right:1px solid var(--tp-line)!important;
  box-shadow:5px 0 24px rgba(35,39,65,.025);
}
[data-testid="stSidebar"] > div:first-child {padding-top:1.1rem}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p {color:var(--tp-muted)!important}
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"] {
  min-height:43px!important; margin:3px 5px!important; padding:8px 12px!important;
  border:1px solid transparent!important; border-radius:11px!important;
  background:transparent!important; color:#596075!important; box-shadow:none!important;
  transition:background .16s ease,border-color .16s ease,color .16s ease;
}
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"]:hover {
  background:#f7f5ff!important; border-color:#eee9ff!important; color:var(--tp-accent-dark)!important;
}
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"][aria-current="page"],
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"][aria-current="true"] {
  background:var(--tp-accent-soft)!important; border-color:#e5deff!important;
  color:var(--tp-accent-dark)!important; font-weight:800!important;
}
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"] p {color:inherit!important;font-weight:inherit!important}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] strong {color:var(--tp-ink)!important}
.tp-sidebar-brand {padding:13px 14px 15px;margin:0 4px 16px;border:1px solid var(--tp-line);border-radius:15px;background:linear-gradient(135deg,#fff 0%,#f7f5ff 100%)}
.tp-brand-mark {display:inline-flex;width:34px;height:34px;align-items:center;justify-content:center;border-radius:10px;background:linear-gradient(135deg,#7657df,#4d91e8);color:#fff;font-size:17px;font-weight:900;margin-right:9px;vertical-align:middle}
.tp-brand-name {font-size:16px;font-weight:850;letter-spacing:-.04em;color:var(--tp-ink)}
.tp-brand-sub {font-size:10px;letter-spacing:.13em;text-transform:uppercase;color:var(--tp-muted);font-weight:800;margin-top:7px}
.tp-topbar {display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin:0 0 17px;padding:10px 13px;background:rgba(255,255,255,.82);border:1px solid var(--tp-line);border-radius:13px;box-shadow:0 3px 12px rgba(35,39,65,.025)}
.tp-topbar-left {display:flex;align-items:center;gap:9px;color:var(--tp-ink);font-size:12px;font-weight:800;letter-spacing:.01em}
.tp-topbar-dot {width:8px;height:8px;border-radius:50%;background:#7657df;box-shadow:0 0 0 4px #f0edff}
.tp-topbar-tag {font-size:10px;letter-spacing:.08em;text-transform:uppercase;color:#6551ad;background:#f1edff;border:1px solid #e5deff;padding:5px 9px;border-radius:999px;font-weight:800}
.stApp h1 {color:var(--tp-ink)!important;-webkit-text-fill-color:var(--tp-ink)!important;background:none!important;font-size:clamp(1.65rem,2.6vw,2.35rem)!important;line-height:1.14!important;letter-spacing:-.05em!important;font-weight:850!important;padding:.1rem 0 .25rem!important;margin:.05rem 0 .15rem!important}
.stApp h2 {color:#292e43!important;font-size:1.18rem!important;font-weight:800!important;letter-spacing:-.035em!important;margin-top:1.35rem!important}
.stApp h3 {color:#34394e!important;font-size:1rem!important;font-weight:750!important}
.stApp p,.stApp label,.stApp li {color:#34394e}
[data-testid="stCaptionContainer"],.stCaption {color:var(--tp-muted)!important;font-size:.82rem!important;line-height:1.5!important}
hr {border-color:var(--tp-line)!important;margin:1.25rem 0!important}
div[data-testid="stMetric"] {
  min-height:102px;background:var(--tp-surface)!important;border:1px solid var(--tp-line)!important;
  border-radius:15px!important;padding:15px 17px!important;box-shadow:var(--tp-shadow)!important;
  transition:transform .16s ease,border-color .16s ease,box-shadow .16s ease;
}
div[data-testid="stMetric"]:hover {transform:translateY(-2px);border-color:#d8d0fa!important;box-shadow:0 10px 26px rgba(74,57,140,.07)!important}
div[data-testid="stMetricLabel"] {color:var(--tp-muted)!important;font-size:.76rem!important;font-weight:750!important;letter-spacing:.015em}
div[data-testid="stMetricValue"] {color:var(--tp-ink)!important;font-size:clamp(1.25rem,2vw,1.75rem)!important;font-weight:850!important;letter-spacing:-.045em}
div[data-testid="stMetricDelta"] {font-size:.76rem!important;font-weight:700!important}
[data-testid="stDataFrame"],[data-testid="stTable"] {
  background:#fff!important;border:1px solid var(--tp-line)!important;border-radius:13px!important;
  overflow:hidden!important;box-shadow:0 4px 16px rgba(35,39,65,.035)!important;
}
[data-testid="stDataFrame"] [role="grid"] {background:#fff!important}
[data-testid="stDataFrame"] [role="columnheader"] {background:#f8f8fc!important;color:#60677a!important;font-weight:800!important}
[data-testid="stDataFrame"] [role="gridcell"] {color:#30364b!important}
[data-testid="stExpander"] {background:#fff!important;border:1px solid var(--tp-line)!important;border-radius:13px!important;box-shadow:0 3px 12px rgba(35,39,65,.025)!important;overflow:hidden}
[data-testid="stExpander"] summary {font-weight:750!important;color:var(--tp-ink)!important}
[data-testid="stAlert"] {border-radius:12px!important;border:1px solid var(--tp-line)!important}
.stButton>button,.stFormSubmitButton>button,.stDownloadButton>button {
  min-height:42px!important;border-radius:10px!important;background:#f1edff!important;
  color:#5b40bf!important;border:1px solid #e3dcff!important;box-shadow:none!important;
  font-weight:800!important;padding:0 1.05rem!important;transition:all .16s ease;
}
.stButton>button:hover,.stFormSubmitButton>button:hover,.stDownloadButton>button:hover {
  background:#e9e2ff!important;border-color:#cfc2ff!important;color:#4e32ad!important;transform:translateY(-1px);
}
.stButton>button[kind="primary"],.stFormSubmitButton>button[kind="primary"] {
  background:linear-gradient(110deg,#7657df,#5e68d8)!important;color:#fff!important;border-color:#7057d7!important;
  box-shadow:0 5px 14px rgba(104,80,207,.16)!important;
}
.stButton>button[kind="primary"]:hover,.stFormSubmitButton>button[kind="primary"]:hover {background:linear-gradient(110deg,#6546d0,#515cc9)!important;color:#fff!important}
input,textarea,[data-baseweb="select"]>div,[data-testid="stNumberInput"] input {
  background:#fff!important;color:var(--tp-ink)!important;border:1px solid #dfe1e9!important;border-radius:9px!important;
}
input:focus,textarea:focus,[data-baseweb="select"]>div:focus-within {
  border-color:#9b86e8!important;box-shadow:0 0 0 2px rgba(112,82,216,.10)!important;
}
[data-baseweb="tab-list"] {gap:7px!important;border-bottom:0!important;padding:4px 0 10px!important}
[data-baseweb="tab"] {background:#fff!important;border:1px solid var(--tp-line)!important;border-radius:9px!important;padding:7px 15px!important;color:#62697b!important;font-weight:750!important}
[data-baseweb="tab"][aria-selected="true"] {background:var(--tp-accent-soft)!important;color:var(--tp-accent-dark)!important;border-color:#e2dbff!important}
[data-baseweb="tab-highlight"] {display:none!important}
[data-testid="stRadio"] [role="radiogroup"] {gap:8px}
[data-testid="stRadio"] label {background:#fff;border:1px solid var(--tp-line);border-radius:9px;padding:5px 12px}
[data-testid="stProgressBar"]>div>div {background:linear-gradient(90deg,#7657df,#4f9fe7)!important}
.tp-bar,.radar-marketline {background:#fff!important;border:1px solid var(--tp-line)!important;border-radius:12px!important;box-shadow:0 3px 12px rgba(35,39,65,.025)!important;color:var(--tp-muted)!important}
.tp-bar {padding:.7rem .9rem!important}
.tp-bar b,.radar-marketline b {color:var(--tp-ink)!important}
.tp-grid {gap:9px!important;background:transparent!important;border:0!important}
.tp-cell {background:#fff!important;border:1px solid var(--tp-line)!important;border-radius:12px!important;padding:.8rem .95rem!important;box-shadow:0 3px 12px rgba(35,39,65,.025)!important}
.tp-k {color:var(--tp-muted)!important;font-size:.68rem!important;letter-spacing:.07em!important;text-transform:uppercase}
.tp-v {color:var(--tp-ink)!important;font-size:1.2rem!important;font-weight:850!important}
.tp-up {color:var(--tp-green)!important;background:var(--tp-green-bg)!important;border-color:#cdebdc!important}
.tp-dn {color:var(--tp-red)!important;background:var(--tp-red-bg)!important;border-color:#f2d4da!important}
.tp-wait {color:var(--tp-amber)!important;background:var(--tp-amber-bg)!important;border-color:#f0e1bc!important}
.tp-info {color:var(--tp-blue)!important;background:var(--tp-blue-bg)!important;border-color:#d8e6fb!important}
.tp-chip {font-size:.67rem!important;font-weight:850!important;letter-spacing:.04em!important}
.radar-marketline {display:flex;gap:10px 22px;flex-wrap:wrap;margin:.6rem 0 1.1rem;padding:12px 15px}
a {color:#6548c5}
.tp-home-hero {position:relative;overflow:hidden;margin:.5rem 0 1.35rem;padding:clamp(1.1rem,2.5vw,1.8rem);border:1px solid #e5e0fb;border-radius:17px;background:linear-gradient(115deg,#fff 0%,#f5f2ff 58%,#eef5ff 100%);box-shadow:0 8px 24px rgba(65,54,128,.045)}
.tp-home-hero:after {content:"";position:absolute;width:220px;height:220px;right:-55px;top:-115px;border-radius:50%;background:radial-gradient(circle,rgba(124,98,226,.13),rgba(124,98,226,0) 70%)}
.tp-home-eyebrow {position:relative;z-index:1;color:#7052d8;font-size:10px;font-weight:900;letter-spacing:.15em}
.tp-home-heading {position:relative;z-index:1;margin:.5rem 0 .35rem;color:#252a40;font-size:clamp(1.25rem,2.3vw,1.8rem);font-weight:850;letter-spacing:-.045em;line-height:1.2}
.tp-home-copy {position:relative;z-index:1;max-width:760px;color:#73798a;font-size:.9rem;line-height:1.55}
@media(max-width:700px) {
  [data-testid="stMainBlockContainer"],.block-container {padding:.8rem .72rem 2.5rem!important}
  .stApp h1 {font-size:1.62rem!important}
  .stApp h2 {font-size:1.08rem!important}
  .tp-topbar {padding:9px 10px;margin-bottom:13px}
  .tp-topbar-tag {font-size:9px}
  div[data-testid="stMetric"] {min-height:84px;padding:10px 11px!important;border-radius:12px!important}
  div[data-testid="stMetricValue"] {font-size:1.2rem!important}
  [data-baseweb="tab-list"] {overflow-x:auto;flex-wrap:nowrap}
  [data-baseweb="tab"] {padding:7px 11px!important;font-size:.78rem!important;white-space:nowrap}
  [data-testid="stDataFrame"] {font-size:.76rem!important}
  .tp-grid {grid-template-columns:repeat(2,minmax(0,1fr))}
}

/* TraderPrp dark theme: high-contrast surfaces and readable typography */
:root {
  color-scheme: dark;
  --tp-bg:#0b1220; --tp-surface:#121d2e; --tp-surface-2:#18263a;
  --tp-ink:#f1f5fb; --tp-muted:#a9b7ca; --tp-line:#2b3a50;
  --tp-accent:#9b8cff; --tp-accent-dark:#c0b7ff; --tp-accent-soft:#29264a;
  --tp-green:#48d6a0; --tp-green-bg:#12382f; --tp-red:#ff7b8d; --tp-red-bg:#3c202b;
  --tp-amber:#f5c66c; --tp-amber-bg:#3b3020; --tp-blue:#82b8ff; --tp-blue-bg:#1b3049;
  --tp-shadow:0 10px 28px rgba(0,0,0,.22);
}
html,body,.stApp,[data-testid="stAppViewContainer"],[data-testid="stMain"],[data-testid="stMainBlockContainer"],.block-container {
  background:#0b1220!important;color:#e8eef7!important;color-scheme:dark!important;
}
[data-testid="stHeader"] {background:rgba(11,18,32,.94)!important;border-bottom:1px solid #26364b!important}
[data-testid="stSidebar"] {background:#101a2a!important;border-right:1px solid #2b3a50!important}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p,
[data-testid="stSidebar"] label {color:#b8c5d8!important}
.tp-sidebar-brand {background:linear-gradient(135deg,#17243a,#202344)!important;border-color:#35445e!important}
.tp-brand-name,.tp-topbar-left {color:#f1f5fb!important}
.tp-brand-sub {color:#a9b7ca!important}
.tp-topbar {background:#121d2e!important;border-color:#2b3a50!important;box-shadow:0 5px 18px rgba(0,0,0,.16)!important}
.tp-topbar-tag {background:#29264a!important;border-color:#51468a!important;color:#d0c9ff!important}
.stApp h1,.stApp h2,.stApp h3,.stApp h4,.stApp h5,.stApp h6,
[data-testid="stMarkdownContainer"] h1,[data-testid="stMarkdownContainer"] h2,[data-testid="stMarkdownContainer"] h3 {
  color:#f4f7fc!important;-webkit-text-fill-color:#f4f7fc!important;
}
.stApp p,.stApp label,.stApp li,.stApp span,.stApp small,
[data-testid="stMarkdownContainer"] p,[data-testid="stMarkdownContainer"] li {color:#d0d9e7}
[data-testid="stCaptionContainer"],.stCaption,.stApp [data-testid="stCaptionContainer"] p {color:#a9b7ca!important}
hr {border-color:#2b3a50!important}
div[data-testid="stMetric"],[data-testid="metric-container"] {
  background:#152237!important;border:1px solid #34445d!important;color:#f4f7fc!important;box-shadow:var(--tp-shadow)!important
}
div[data-testid="stMetricLabel"],div[data-testid="stMetricLabel"] * {color:#b8c6d9!important}
div[data-testid="stMetricValue"],div[data-testid="stMetricValue"] * {color:#f7f9fd!important}
div[data-testid="stMetricDelta"] {color:#cbd5e3!important}
[data-testid="stDataFrame"],[data-testid="stTable"],[data-testid="stDataFrame"] [role="grid"] {background:#121d2e!important;border-color:#34445d!important}
[data-testid="stDataFrame"] [role="columnheader"] {background:#1d2b40!important;color:#e6edf7!important}
[data-testid="stDataFrame"] [role="gridcell"] {background:#121d2e!important;color:#e0e8f3!important}
[data-testid="stExpander"] {background:#121d2e!important;border-color:#34445d!important}
[data-testid="stExpander"] summary,[data-testid="stExpander"] summary p {color:#eef3fa!important}
[data-testid="stAlert"] {background:#17263a!important;border-color:#3a4c66!important;color:#e8eef7!important}
[data-testid="stAlert"] p,[data-testid="stAlert"] div {color:#e8eef7!important}
.stButton>button,.stFormSubmitButton>button,.stDownloadButton>button {
  background:#252449!important;color:#e6e0ff!important;border:1px solid #51488b!important
}
.stButton>button:hover,.stFormSubmitButton>button:hover,.stDownloadButton>button:hover {
  background:#34305f!important;color:#fff!important;border-color:#8274d6!important
}
.stButton>button[kind="primary"],.stFormSubmitButton>button[kind="primary"] {
  background:linear-gradient(110deg,#7868df,#526fc8)!important;color:#fff!important;border-color:#9386ef!important
}
input,textarea,[data-baseweb="select"]>div,[data-testid="stNumberInput"] input,
[data-baseweb="input"]>div,[data-baseweb="textarea"] {
  background:#111d2e!important;color:#f1f5fb!important;border-color:#43536b!important
}
input::placeholder,textarea::placeholder {color:#8f9eb3!important}
[data-baseweb="popover"],[data-baseweb="menu"],[role="listbox"],[role="option"] {background:#17243a!important;color:#eef3fa!important}
[data-baseweb="tab"] {background:#152237!important;border-color:#34445d!important;color:#c0ccdc!important}
[data-baseweb="tab"][aria-selected="true"] {background:#29264a!important;color:#e0dbff!important;border-color:#6256a0!important}
[data-testid="stRadio"] label,[data-testid="stCheckbox"] label {background:#152237!important;border-color:#34445d!important;color:#e0e8f3!important}
.tp-bar,.radar-marketline,.tp-cell {background:#152237!important;border-color:#34445d!important;color:#d0d9e7!important}
.tp-bar b,.radar-marketline b,.tp-v {color:#f4f7fc!important}
.tp-k {color:#a9b7ca!important}
.tp-up {color:#62e1b0!important;background:#12382f!important;border-color:#23664f!important}
.tp-dn {color:#ff9aa7!important;background:#3c202b!important;border-color:#75404d!important}
.tp-wait {color:#f5cf7d!important;background:#3b3020!important;border-color:#6e5930!important}
.tp-info {color:#9cc9ff!important;background:#1b3049!important;border-color:#365c86!important}
.tp-home-hero {background:linear-gradient(115deg,#152237 0%,#1b2340 58%,#172d43 100%)!important;border-color:#354563!important;box-shadow:var(--tp-shadow)!important}
.tp-home-eyebrow {color:#b9adff!important}
.tp-home-heading {color:#f5f7fc!important}
.tp-home-copy {color:#c0ccdc!important}
a {color:#b8aaff!important}
[data-testid="stProgressBar"]>div {background:#27364b!important}
[data-testid="stProgressBar"]>div>div {background:linear-gradient(90deg,#8a78ed,#5b9be6)!important}


[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"] {
  background:transparent!important;color:#c3cede!important;border-color:transparent!important
}
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"] p {color:inherit!important}
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"]:hover {
  background:#202d45!important;color:#e8e2ff!important;border-color:#3d4770!important
}
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"][aria-current="page"],
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"][aria-current="true"] {
  background:#29264a!important;color:#e0dbff!important;border-color:#6256a0!important
}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] strong {color:#f1f5fb!important}
[data-testid="stSelectbox"] label,[data-testid="stSlider"] label,
[data-testid="stMultiSelect"] label,[data-testid="stTextInput"] label {color:#dce5f1!important}


/* Final Dark Pro normalization: overrides legacy light-theme rules and inline component palettes. */
:root {
  color-scheme:dark!important;
  --tp-bg:#0b1220!important; --tp-surface:#121d2e!important; --tp-surface-2:#19283d!important;
  --tp-ink:#f4f7fc!important; --tp-muted:#aebbd0!important; --tp-line:#304159!important;
}
html,body,.stApp,[data-testid="stAppViewContainer"],[data-testid="stMain"],
[data-testid="stMainBlockContainer"],.block-container,
[data-testid="stVerticalBlock"],[data-testid="stHorizontalBlock"] {
  background-color:#0b1220!important;color:#e8eef7!important;
}
[data-testid="stMain"] [data-testid="stMarkdownContainer"],
[data-testid="stMain"] [data-testid="stMarkdownContainer"] p,
[data-testid="stMain"] [data-testid="stMarkdownContainer"] li,
[data-testid="stMain"] [data-testid="stMarkdownContainer"] label {color:#d7e0ed!important}
[data-testid="stMain"] h1,[data-testid="stMain"] h2,[data-testid="stMain"] h3,
[data-testid="stMain"] h4,[data-testid="stMain"] h5,[data-testid="stMain"] h6 {
  color:#f6f8fc!important;-webkit-text-fill-color:#f6f8fc!important;
  opacity:1!important;text-shadow:none!important;
}
[data-testid="stCaptionContainer"],[data-testid="stCaptionContainer"] *,
.stCaption,.stCaption * {color:#aebbd0!important;opacity:1!important}
[data-testid="stSidebar"] {background:#101a2a!important}
[data-testid="stSidebar"] * {color:#d0daea}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p {color:#b7c5d9!important}
[data-testid="stMetric"],[data-testid="metric-container"],
div[data-testid="stMetric"] {
  background:#152237!important;background-image:none!important;border:1px solid #344761!important;
  border-radius:14px!important;box-shadow:0 8px 24px rgba(0,0,0,.2)!important;color:#f4f7fc!important;
}
[data-testid="stMetricLabel"],[data-testid="stMetricLabel"] *,
[data-testid="stMetricValue"],[data-testid="stMetricValue"] *,
[data-testid="stMetricDelta"] {opacity:1!important}
[data-testid="stMetricLabel"],[data-testid="stMetricLabel"] * {color:#bdcadd!important}
[data-testid="stMetricValue"],[data-testid="stMetricValue"] * {color:#fff!important}
[data-testid="stDataFrame"],[data-testid="stTable"],[data-testid="stDataFrame"] [role="grid"],
[data-testid="stDataFrame"] [role="gridcell"] {
  background:#121d2e!important;color:#e5edf7!important;border-color:#344761!important;
}
[data-testid="stDataFrame"] [role="columnheader"] {background:#1e2c42!important;color:#f0f4fa!important}
[data-testid="stExpander"],[data-testid="stPopover"],[data-testid="stForm"],
[data-testid="stContainer"] {
  background-color:#121d2e!important;border-color:#304159!important;color:#e8eef7!important;
}
[data-testid="stExpander"] summary,[data-testid="stExpander"] summary * {color:#f0f4fa!important}
[data-testid="stAlert"] {background:#17263a!important;color:#edf3fb!important;border:1px solid #3b506b!important}
[data-testid="stAlert"] * {color:#edf3fb!important}
.stButton>button,.stFormSubmitButton>button,.stDownloadButton>button {
  background:#29264a!important;background-image:none!important;color:#e8e4ff!important;
  border:1px solid #5b5292!important;box-shadow:none!important;
}
.stButton>button:hover,.stFormSubmitButton>button:hover,.stDownloadButton>button:hover {
  background:#393365!important;color:#fff!important;border-color:#9488e8!important;
}
.stButton>button[kind="primary"],.stFormSubmitButton>button[kind="primary"] {
  background:linear-gradient(110deg,#806ee8,#557bd2)!important;color:#fff!important;border-color:#9a8df0!important;
}
input,textarea,[data-baseweb="input"]>div,[data-baseweb="textarea"],
[data-baseweb="select"]>div,[data-testid="stNumberInput"] input {
  background:#111d2e!important;background-color:#111d2e!important;color:#f4f7fc!important;
  border-color:#465873!important;caret-color:#fff!important;
}
input::placeholder,textarea::placeholder {color:#9baac0!important;opacity:1!important}
[data-baseweb="popover"],[data-baseweb="menu"],[role="listbox"],[role="option"] {
  background:#18263b!important;color:#edf3fb!important;
}
[data-baseweb="tab"] {background:#152237!important;color:#cbd6e5!important;border-color:#344761!important}
[data-baseweb="tab"][aria-selected="true"] {background:#302b56!important;color:#f0ecff!important;border-color:#7064b1!important}
[data-testid="stRadio"] label,[data-testid="stCheckbox"] label {
  background:#152237!important;color:#e5edf7!important;border-color:#344761!important;
}
.tp-sidebar-brand,.tp-topbar,.tp-bar,.radar-marketline,.tp-cell {
  background:#152237!important;background-image:none!important;border-color:#344761!important;color:#dce5f1!important;
}
.tp-brand-name,.tp-topbar-left,.tp-bar b,.radar-marketline b,.tp-v,
.tp-home-heading {color:#f6f8fc!important}
.tp-brand-sub,.tp-k,.tp-home-copy {color:#b5c3d7!important}
.tp-topbar-tag {background:#302b56!important;color:#ded8ff!important;border-color:#62589b!important}
.tp-home-hero {background:linear-gradient(115deg,#152237 0%,#1b2340 58%,#172d43 100%)!important;border-color:#3a4b68!important}
.tp-up {background:#12382f!important;color:#72e7bb!important;border-color:#286c55!important}
.tp-dn {background:#3c202b!important;color:#ffabb5!important;border-color:#754452!important}
.tp-wait {background:#3b3020!important;color:#f8d58b!important;border-color:#715b31!important}
.tp-info {background:#1b3049!important;color:#a8d0ff!important;border-color:#3c638d!important}
[data-testid="stProgressBar"]>div {background:#26364d!important}
[data-testid="stProgressBar"]>div>div {background:linear-gradient(90deg,#8b79ef,#5d9de8)!important}
a {color:#bdb1ff!important}
</style>"""

def apply_theme():
    """Apply shared TraderPrp styling and a consistent brand/navigation frame."""
    st.markdown(THEME_CSS, unsafe_allow_html=True)
    st.sidebar.markdown(
        '<div class="tp-sidebar-brand">'
        '<span class="tp-brand-mark">T</span><span class="tp-brand-name">TraderPrp</span>'
        '<div class="tp-brand-sub">Market intelligence · NSE + BSE</div></div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="tp-topbar">'
        '<div class="tp-topbar-left"><span class="tp-topbar-dot"></span>TRADERPRP <span style="color:#a0a5b3;font-weight:600">/ Trading Intelligence</span></div>'
        '<div class="tp-topbar-tag">NSE + BSE · CASH EQUITY</div>'
        '</div>',
        unsafe_allow_html=True,
    )
