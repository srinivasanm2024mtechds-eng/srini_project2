# utils/instagram.py
import os
import pandas as pd
from typing import Optional, Tuple

__all__ = ["fetch_instagram_insights"]

# Env fallbacks (optional)
IG_ACCESS_TOKEN_ENV = os.getenv("IG_ACCESS_TOKEN") or os.getenv("INSTAGRAM_ACCESS_TOKEN")
IG_PAGE_ID_ENV = os.getenv("IG_BUSINESS_ACCOUNT_ID") or os.getenv("IG_PAGE_ID")

def _graph_api_fetch(access_token: str, page_id: str, limit: int = 25) -> Tuple[Optional[pd.DataFrame], str]:
    """
    Fetch recent media for the Business/Creator account using Instagram Graph API.
    Returns (df, message). Never raises.
    """
    if not (access_token and page_id):
        return None, "Instagram: missing access token or page id."

    try:
        import requests

        base = "https://graph.facebook.com/v18.0"
        fields = "id,caption,media_type,comments_count,like_count,permalink,timestamp"
        params = {
            "fields": fields,
            "limit": limit,
            "access_token": access_token,
        }
        r = requests.get(f"{base}/{page_id}/media", params=params, timeout=20)
        j = r.json()
        items = j.get("data") or []

        if not items:
            return None, "Instagram: API returned no media (permissions or empty feed)."

        df = pd.json_normalize(items)
        # Ensure expected columns
        for col in ["id", "caption", "media_type", "comments_count", "like_count", "permalink", "timestamp"]:
            if col not in df.columns:
                df[col] = None
        # Coerce types
        for c in ["comments_count", "like_count"]:
            df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0).astype(int)
        df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")

        df = df[["timestamp", "like_count", "comments_count", "caption", "permalink", "id", "media_type"]]
        return df.sort_values("timestamp", ascending=False), "Instagram: live data via Graph API."
    except Exception as e:
        return None, f"Instagram Graph API error: {e}"

def _csv_fallback(path: str = "data/instagram_fallback.csv", limit: int = 25) -> Tuple[Optional[pd.DataFrame], str]:
    """
    Fallback CSV with columns:
    id,caption,media_type,comments_count,like_count,permalink,timestamp
    Returns (df, message). Never raises.
    """
    try:
        if not os.path.exists(path):
            return None, f"Instagram: fallback CSV not found at {path}."
        df = pd.read_csv(path)
        if df.empty:
            return None, "Instagram: fallback CSV is empty."
        for c in ["comments_count", "like_count"]:
            if c in df.columns:
                df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0).astype(int)
        if "timestamp" in df.columns:
            df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")
        keep = ["timestamp", "like_count", "comments_count", "caption", "permalink", "id", "media_type"]
        for k in keep:
            if k not in df.columns:
                df[k] = None
        df = df[keep].sort_values("timestamp", ascending=False)
        return df.head(limit), "Instagram: showing fallback CSV data."
    except Exception as e:
        return None, f"Instagram CSV error: {e}"

def fetch_instagram_insights(
    access_token: Optional[str] = None,
    page_id: Optional[str] = None,
    limit: int = 25,
    fallback_csv: str = "data/instagram_fallback.csv",
) -> Tuple[Optional[pd.DataFrame], str]:
    """
    Public API: matches app.py call pattern (returns (df, message_string)).
    """
    # Prefer explicit inputs; else try env-based
    token = access_token or IG_ACCESS_TOKEN_ENV
    pid = page_id or IG_PAGE_ID_ENV

    # 1) Try live Graph API
    df, msg = _graph_api_fetch(token, pid, limit=limit)
    if df is not None:
        return df, msg

    # 2) Fallback to CSV
    df2, msg2 = _csv_fallback(fallback_csv, limit=limit)
    if df2 is not None:
        return df2, msg2

    # 3) Nothing
    return None, (msg if df is None else "") + (" | " if df is None else "") + msg2
