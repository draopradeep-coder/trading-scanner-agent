import streamlit as st

st.set_page_config(page_title="TraderPrp | Trading Scanner", page_icon="📈", layout="wide")

pages = {
    "Home": [
        st.Page("pages/0_Home.py", title="Home", icon="🏠", default=True),
    ],
    "Stock Research": [
        st.Page("pages/1_Stock_Universe.py", title="Stock Universe", icon="📚"),
        st.Page("pages/2_Automatic_Scanner.py", title="Automatic Scanner", icon="🔎"),
        st.Page("pages/11_Stock_Recommendations.py", title="Stock Recommendations", icon="🎯"),
    ],
    "Trade Planning": [
        st.Page("pages/10_Intraday_Trade_Plan.py", title="Intraday Trade Plan", icon="⚡"),
        st.Page("pages/9_Swing_Trade_Plan.py", title="Swing Trade Plan", icon="📈"),
        st.Page("pages/8_Trade_Monitor.py", title="Trade Monitor", icon="📋"),
        st.Page("pages/7_Intraday_Analyzer.py", title="Intraday Analyzer", icon="📊"),
    ],
    "Market Intelligence": [
        st.Page("pages/3_Market_Breadth.py", title="Market Breadth", icon="📊"),
        st.Page("pages/4_Sector_Rotation.py", title="Sector Rotation", icon="🏭"),
    ],
    "Tools": [
        st.Page("pages/5_Excel_Dashboard.py", title="Excel Dashboard", icon="📁"),
        st.Page("pages/6_Historical_Backtest.py", title="Historical Backtest", icon="🧪"),
    ],
}

page = st.navigation(pages)
page.run()
