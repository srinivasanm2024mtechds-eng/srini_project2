# utils/trends.py
import os
import pandas as pd

__all__ = ["get_trends"]

# ---------- Key loading ----------
def _read_serpapi_key():
    """Prefer Streamlit secrets, else env variables."""
    try:
        import streamlit as st  # only available when app runs
        key = st.secrets.get("SERPAPI_KEY") or st.secrets.get("SERPAPI_API_KEY")
        if key:
            return key
    except Exception:
        pass
    return os.getenv("SERPAPI_KEY") or os.getenv("SERPAPI_API_KEY")

SERPAPI_KEY = _read_serpapi_key()


# ---------- SerpAPI ----------
def _try_serpapi(keywords, geo, timeframe):
    if not SERPAPI_KEY:
        return None, None
    try:
        from serpapi import GoogleSearch
        q = ", ".join(keywords[:5])
        params = {
            "engine": "google_trends",
            "q": q,
            "geo": geo,
            "date": timeframe,
            "api_key": SERPAPI_KEY,
        }
        data = GoogleSearch(params).get_dict()
        timeline = (data.get("interest_over_time") or {}).get("timeline_data", [])
        if not timeline:
            return None, None

        dates, series = [], {k: [] for k in keywords[:5]}
        for row in timeline:
            dt = pd.to_datetime(row.get("date"), errors="coerce")
            if pd.isna(dt):
                continue
            dates.append(dt)
            vals = row.get("values", [])
            for i, k in enumerate(keywords[:5]):
                v = vals[i].get("extracted_value", vals[i].get("value")) if i < len(vals) else 0
                series[k].append(v if v is not None else 0)

        if not dates:
            return None, None

        df = pd.DataFrame({"date": dates, **series}).set_index("date")
        related = data.get("related_queries") or {}
        return df, related
    except Exception:
        return None, None


# ---------- PyTrends ----------
def _try_pytrends(keywords, geo, timeframe):
    try:
        from pytrends.request import TrendReq
        pt = TrendReq(
            hl="en-US",
            tz=330,
            retries=3,
            backoff_factor=0.4,
            requests_args={"headers": {"User-Agent": "Mozilla/5.0 (TrendsApp)"}},
        )
        pt.build_payload(keywords, timeframe=timeframe, geo=geo)
        df = pt.interest_over_time()
        related = pt.related_queries()
        if df is None or df.empty:
            return None, None
        if "isPartial" in df.columns:
            df = df.drop(columns=["isPartial"])
        return df, related
    except Exception:
        return None, None


# ---------- CSV fallback ----------
def _try_csv(fallback_csv, keywords):
    try:
        if not os.path.exists(fallback_csv):
            return None
        df = pd.read_csv(fallback_csv, parse_dates=["date"])
        if df.empty or "date" not in df.columns:
            return None
        cols = ["date"] + [k for k in keywords if k in df.columns]
        if len(cols) <= 1:
            return None
        return df[cols].set_index("date")
    except Exception:
        return None


# ---------- Public API ----------
def get_trends(keywords, geo="IN", timeframe="today 3-m", fallback_csv="data/trends_fallback.csv"):
    """
    Try SerpAPI -> PyTrends -> CSV.
    Returns (df, related, source) where source ∈ {"serpapi","pytrends","csv","none"}.
    """
    # 1) SerpAPI
    df, rel = _try_serpapi(keywords, geo, timeframe)
    if df is not None:
        return df, (rel or {}), "serpapi"

    # 2) PyTrends
    df, rel = _try_pytrends(keywords, geo, timeframe)
    if df is not None:
        return df, (rel or {}), "pytrends"

    # 3) CSV
    df = _try_csv(fallback_csv, keywords)
    if df is not None:
        return df, {}, "csv"

    return None, None, "none"
