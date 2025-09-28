# app.py — Fashion Jewellery Dashboard with Google Trends and Instagram Insights
import os
import warnings
warnings.filterwarnings("ignore", category=FutureWarning)

import pandas as pd
import numpy as np
import streamlit as st
from datetime import timedelta
from streamlit_autorefresh import st_autorefresh

# make dotenv optional (won't crash if not installed)
try:
    from dotenv import load_dotenv
except ImportError:
    def load_dotenv(*args, **kwargs):
        return False

import socket
import traceback

# Import custom modules and environment settings
from utils.forecasting import build_forecast
from utils.inventory import reorder_plan
from utils.trends import get_trends
from utils.instagram import fetch_instagram_insights
from config.settings import (
    SERVICE_LEVELS,
    DEFAULT_TREND_GEO,
    DEFAULT_TREND_TIMEFRAME,
    MAX_TREND_KEYWORDS,
)

# Load environment variables from .env
load_dotenv()
SERPAPI_KEY = os.environ.get("SERPAPI_KEY") or os.environ.get("SERPAPI_API_KEY")

# Streamlit page config
st.set_page_config(page_title="Fashion Jewellery Dashboard", layout="wide")
st.title("🛍️ Storeycart")

# Auto-refresh every 5 minutes
st_autorefresh(interval=300 * 1000, key="auto_refresh")

# ---------------- Sidebar ----------------
with st.sidebar:
    st.header("⚙️ Settings")
    forecast_horizon = st.slider("Forecast horizon (days)", 7, 60, 14)

    # pick service level and extract z-score (float)
    service_level = st.selectbox("Service level", list(SERVICE_LEVELS.keys()), index=1)
    level_cfg = SERVICE_LEVELS[service_level]
    z_score = float(level_cfg.get("z", 1.28))
    max_items = int(level_cfg.get("max_items", 20))

    st.markdown("---")
    st.subheader("Google Trends")
    trend_geo = st.text_input("Country code (e.g., IN, US)", value=DEFAULT_TREND_GEO)
    timeframe_options = ["now 1-H", "now 4-H", "now 7-d", "today 3-m", "today 12-m"]
    tf_index = timeframe_options.index(DEFAULT_TREND_TIMEFRAME) if DEFAULT_TREND_TIMEFRAME in timeframe_options else 3
    trend_timeframe = st.selectbox("Timeframe", timeframe_options, index=tf_index)

    st.markdown("---")
    st.subheader("Instagram")
    ig_token = st.text_input("Access Token (optional)", type="password")
    ig_page_id = st.text_input("Page ID (optional)")

    if SERPAPI_KEY:
        st.caption("SERPAPI key detected.")
    else:
        st.caption("❌ No SERPAPI key found")   

# ---------------- Helpers ----------------
@st.cache_data(ttl=30)
def load_csv(path, parse_dates=None):
    if not os.path.exists(path):
        return None
    return pd.read_csv(path, parse_dates=parse_dates)

def check_network():
    try:
        socket.create_connection(("www.google.com", 80), timeout=3)
        return True
    except Exception:
        return False

def safe_get_trends(keywords, geo, timeframe):
    """Wrap get_trends; always return (df, related, 'source' or error string)."""
    try:
        if not keywords or not isinstance(keywords, list) or not all(keywords):
            return None, None, "No valid keywords provided for Google Trends."
        keywords = keywords[:MAX_TREND_KEYWORDS]
        df_tr, rel, source = get_trends(keywords, geo=geo, timeframe=timeframe)
        if df_tr is None or len(df_tr) == 0:
            return None, None, "Google Trends unavailable (network, rate limits, or no data)."
        return df_tr, rel, source
    except Exception as e:
        return None, None, f"Google Trends error: {e}\n{traceback.format_exc()}"

# ---------------- Load data ----------------
sales = load_csv("data/sales.csv", parse_dates=["date"])
inv = load_csv("data/inventory.csv")
sku_map = load_csv("data/sku_map.csv")

if sales is None or inv is None:
    st.error("Please ensure data/sales.csv and data/inventory.csv exist.")
    st.stop()

required_sales_cols = {"date", "sku", "product_name", "qty", "price"}
required_inv_cols = {"sku", "product_name", "on_hand", "lead_time_days", "unit_cost"}
if not required_sales_cols.issubset(sales.columns):
    st.error(f"sales.csv must contain columns: {sorted(required_sales_cols)}")
    st.stop()
if not required_inv_cols.issubset(inv.columns):
    st.error(f"inventory.csv must contain columns: {sorted(required_inv_cols)}")
    st.stop()

# ---------------- KPIs ----------------
sales["date"] = pd.to_datetime(sales["date"], errors="coerce")
today = pd.to_datetime(sales["date"]).max()
last_30 = today - timedelta(days=30)
sales_30 = sales[sales["date"] >= last_30]
rev_30 = float((sales_30["qty"] * sales_30["price"]).sum())

top_sku_30 = (
    sales_30.groupby(["sku", "product_name"])["qty"].sum()
    .sort_values(ascending=False).head(1)
)

k1, k2, k3, k4 = st.columns(4)
k1.metric("📆 Data thru", today.strftime("%Y-%m-%d") if pd.notnull(today) else "—")
k2.metric("💰 Revenue (30d)", f"₹{rev_30:,.0f}")
if len(top_sku_30):
    (sku_top, prod_top), qty_top = top_sku_30.index[0], int(top_sku_30.iloc[0])
    k3.metric("🏆 Top SKU (30d)", prod_top, delta=f"{qty_top} sold")
else:
    k3.metric("🏆 Top SKU (30d)", "—")
k4.metric("📦 SKUs tracked", int(inv["sku"].nunique()))

st.divider()

# ---------------- Forecast + Reorder ----------------
fore = build_forecast(sales, forecast_horizon)
plan = reorder_plan(inv, fore, z_score)  # pass float z-score

# ---------------- Tabs ----------------
tab1, tab2, tab3, tab4 = st.tabs([
    "📝 Reorder Suggestions",
    "🔮 Forecasts",
    "🔎 Google Trends",
    "📸 Instagram Insights"
])

with tab1:
    st.dataframe(plan, hide_index=True, use_container_width=True)

with tab2:
    sku_sel = st.selectbox("Select SKU", sorted(inv["sku"].unique()))
    view = fore[fore["sku"] == sku_sel].sort_values("date")
    if not view.empty:
        st.line_chart(view.set_index("date")["pred_qty"])
        st.dataframe(
            view[["date", "sku", "product_name", "pred_qty"]],
            hide_index=True,
            width="stretch"
        )
    else:
        st.info("No forecast available for the selected SKU.")

with tab3:
    st.info(f"Network connectivity: {'OK' if check_network() else 'FAILED'}")

    # You can swap this to sku_map['google_keyword'].dropna().unique().tolist()
    kws = ['Gold Chain', 'Diamond Earrings', 'Gold Bangles', 'Stone Bracelet', 'Pearl Necklace']
    st.write(f"Google Trends keywords: {kws}")

    if len(kws) == 0:
        st.info("Add keywords in data/sku_map.csv under 'google_keyword'.")
    else:
        df_tr, rel, src_or_err = safe_get_trends(kws, geo=trend_geo, timeframe=trend_timeframe)

        if isinstance(src_or_err, str) and src_or_err.lower() in {"serpapi", "pytrends", "csv"}:
            source = src_or_err.lower()
            badge = {
                "serpapi": "✅ Live via SerpAPI",
                "pytrends": "✅ Live via PyTrends",
                "csv": "⚠️ Live unavailable → fallback CSV",
            }[source]
            st.info(f"Source: {badge}")

            st.caption(f"Google Trends — {trend_geo} • {trend_timeframe}")
            safe_df = df_tr.drop(columns=[c for c in ["isPartial"] if c in df_tr.columns], errors="ignore")
            st.line_chart(safe_df)

            if isinstance(rel, dict) and len(rel) > 0:
                st.markdown("**Top Rising Related Queries**")
                for k, bundle in rel.items():
                    rising = bundle.get("rising")
                    if rising is not None and hasattr(rising, "empty") and not rising.empty:
                        st.write(f"**{k}**")
                        st.dataframe(
                            rising[["query", "value"]].head(5),
                            hide_index=True,
                            width="stretch"
                        )
            else:
                st.caption("No related queries available.")
        else:
            st.error(src_or_err if isinstance(src_or_err, str) else "Unknown Google Trends error.")

with tab4:
    ig_df, ig_msg = fetch_instagram_insights(ig_token, ig_page_id, limit=6)
    if ig_msg:
        st.caption(ig_msg)
    if ig_df is None:
        st.info("Add valid Instagram Access Token and Page ID to view Insights, or provide a fallback CSV.")
    elif ig_df.empty:
        st.write("No posts returned or insufficient permissions.")
    else:
        st.dataframe(
            ig_df[["timestamp", "like_count", "comments_count", "caption", "permalink"]],
            hide_index=True,
            width="stretch" )