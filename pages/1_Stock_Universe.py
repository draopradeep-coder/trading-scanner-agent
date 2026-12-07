import streamlit as st
from ui_theme import apply_theme
import pandas as pd

from universe import load_full_universe
from universe_validation import validate_universe

st.set_page_config(page_title="TraderPrp | Stock Universe", page_icon="📚", layout="wide")

apply_theme()
st.title("📚 NSE + BSE Stock Universe")
st.caption("Exchange listings and validation — universe foundation, not live trading signals.")

@st.cache_data(ttl=3600, show_spinner=False)
def fetch_universe():
    return load_full_universe()

if st.button("🔄 Refresh Stock Universe", type="primary"):
    st.cache_data.clear()

with st.spinner("Fetching exchange listings. This may take a moment..."):
    try:
        universe, source_errors = fetch_universe()
    except Exception as exc:
        st.error(f"Universe download failed: {exc}")
        st.info("The exchange sources may temporarily block or change their download format. Please retry later.")
        st.stop()

valid, issues = validate_universe(universe)
nse_count = int(universe["exchange"].astype(str).str.upper().eq("NSE").sum()) if "exchange" in universe else 0
bse_count = int(universe["exchange"].astype(str).str.upper().eq("BSE").sum()) if "exchange" in universe else 0

# Both exchanges must be present for a full NSE+BSE validation pass.
if nse_count == 0:
    valid = False
    issues = list(issues) + ["No NSE rows loaded."]
if bse_count == 0:
    valid = False
    issues = list(issues) + ["No BSE rows loaded — NSE-only data is not a complete NSE+BSE universe."]

if source_errors:
    st.warning("Some exchange sources reported warnings or errors; results may be partial.")
    for error in source_errors:
        st.caption(str(error))

c1, c2, c3 = st.columns(3)
c1.metric("Total Listing Rows", len(universe))
c2.metric("NSE Rows", nse_count)
c3.metric("BSE Rows", bse_count)

if valid:
    st.success("Validation passed — both NSE and BSE are present.")
else:
    st.warning("Validation returned issues; check exchange coverage.")
if issues:
    for issue in issues:
        st.write("•", issue)

st.subheader("Listing Data")
search = st.text_input("Search symbol, company name or ISIN")
filtered = universe.copy()
if search:
    mask = pd.Series(False, index=filtered.index)
    for col in ["symbol", "name", "isin"]:
        if col in filtered:
            mask |= filtered[col].astype(str).str.contains(search, case=False, na=False)
    filtered = filtered[mask]
exchange_choice = st.selectbox("Exchange", ["All", "NSE", "BSE"])
if exchange_choice != "All" and "exchange" in filtered:
    filtered = filtered[filtered["exchange"].astype(str).str.upper().eq(exchange_choice)]
st.caption(f"Showing {len(filtered)} rows")

# Put the issuer name first so BSE numeric scrip codes do not dominate the
# narrow/mobile table view. Keep the actual exchange code as a separate field.
display = filtered.copy()
if "name" in display.columns:
    display["name"] = display["name"].fillna("").astype(str).str.strip()
    display.loc[display["name"].str.lower().isin(["", "nan", "none", "null"]), "name"] = "Name unavailable"
display = display.rename(columns={
    "name": "Company Name", "symbol": "Scrip Code / Symbol",
    "exchange": "Exchange", "isin": "ISIN", "series": "Series",
})
preferred = ["Company Name", "Scrip Code / Symbol", "Exchange", "ISIN", "Series"]
visible = [column for column in preferred if column in display.columns]
visible += [column for column in display.columns if column not in visible]
st.dataframe(display[visible], use_container_width=True, hide_index=True)
st.download_button("⬇️ Download Universe CSV", data=filtered.to_csv(index=False).encode("utf-8"), file_name="TraderPrp_Stock_Universe.csv", mime="text/csv")
st.caption("Listings are fetched from source files and cached for one hour. Confirm listing eligibility before trading.")
