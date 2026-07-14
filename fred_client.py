"""FRED (Federal Reserve Economic Data) API client. Free, but every request
requires a personal API key (free registration at
https://fred.stlouisfed.org/docs/api/api_key.html) — there's no public demo
key, unlike SEC EDGAR.
"""
import os
from datetime import date

import requests

FRED_API_KEY = os.getenv("FRED_API_KEY", "")
BASE = "https://api.stlouisfed.org/fred/series/observations"

# The series this dashboard tracks — Fed funds rate, the 10Y and 2Y Treasury
# yields, FRED's own pre-computed 10Y-2Y spread, and headline CPI.
SERIES_IDS = {
    "fed_funds_rate": "FEDFUNDS",
    "dgs10": "DGS10",
    "dgs2": "DGS2",
    "curve_spread": "T10Y2Y",
    "cpi": "CPIAUCSL",
}


def fetch_series(series_id: str, limit: int = 100) -> list[tuple[date, float]]:
    """Most recent `limit` observations, oldest first. FRED represents a
    missing observation (e.g. a market holiday for daily series) as the
    literal string "." — those are dropped rather than passed through as
    unparseable data.
    """
    resp = requests.get(
        BASE,
        params={
            "series_id": series_id,
            "api_key": FRED_API_KEY,
            "file_type": "json",
            "sort_order": "desc",
            "limit": limit,
        },
        timeout=15,
    )
    resp.raise_for_status()
    observations = resp.json()["observations"]

    series = []
    for obs in observations:
        if obs["value"] == ".":
            continue
        series.append((date.fromisoformat(obs["date"]), float(obs["value"])))

    return list(reversed(series))  # oldest first, matching macro.py's expected order
