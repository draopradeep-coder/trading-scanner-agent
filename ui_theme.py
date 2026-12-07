"""Shared TraderPrp light dashboard theme for every Streamlit page."""
import streamlit as st

THEME_CSS = r"""<style>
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


</style>"""

def apply_theme():
    """Apply the common responsive light UI skin to the current page."""
    st.markdown(THEME_CSS, unsafe_allow_html=True)
