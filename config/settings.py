# config/settings.py

# Service levels (example tiers: Basic, Standard, Premium)
SERVICE_LEVELS = {
    "basic": {"description": "Basic plan", "max_items": 5, "z": 0.84},
    "standard": {"description": "Standard plan", "max_items": 20, "z": 1.28},
    "premium": {"description": "Premium plan", "max_items": 100, "z": 1.65},
}

# Default Google Trends configuration
DEFAULT_TREND_GEO = "IN"              # Country code (IN = India)
DEFAULT_TREND_TIMEFRAME = "today 3-m" # Last 3 months
MAX_TREND_KEYWORDS = 5                # Limit number of keywords per request
