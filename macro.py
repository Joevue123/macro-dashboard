"""Macro regime classification from FRED time series. Pure logic — no
network/DB. Deliberately reports three independent dimensions (yield curve,
rate trend, inflation level) rather than forcing them into one contrived
composite score.
"""
from datetime import date, timedelta

CURVE_FLAT_BAND = 0.10          # percentage points either side of zero counts as "flat"
RATE_TREND_THRESHOLD_BPS = 0.25  # 25bps move over the lookback window counts as a trend
INFLATION_LOW_THRESHOLD = 2.0    # below this: "low" (near/under the Fed's ~2% target)
INFLATION_HIGH_THRESHOLD = 4.0   # above this: "high"


def find_value_near_date(series: list[tuple[date, float]], target_date: date, tolerance_days: int = 45) -> float | None:
    """Nearest observation to target_date within tolerance_days — FRED series
    are monthly/daily, so "12 months ago" rarely lands on an exact match.
    """
    candidates = [(abs((d - target_date).days), v) for d, v in series if abs((d - target_date).days) <= tolerance_days]
    if not candidates:
        return None
    return min(candidates, key=lambda c: c[0])[1]


def latest_value(series: list[tuple[date, float]]) -> tuple[date, float] | None:
    if not series:
        return None
    return max(series, key=lambda p: p[0])


def compute_yoy_change(series: list[tuple[date, float]]) -> float | None:
    """Percentage change vs. the observation closest to 12 months before the
    latest one. None if there's no latest point or nothing near a year ago.
    """
    latest = latest_value(series)
    if latest is None:
        return None
    latest_date, latest_val = latest

    year_ago_val = find_value_near_date(series, latest_date - timedelta(days=365))
    if year_ago_val is None or year_ago_val == 0:
        return None

    return (latest_val - year_ago_val) / year_ago_val * 100


def classify_curve_regime(spread: float, flat_band: float = CURVE_FLAT_BAND) -> str:
    if spread <= -flat_band:
        return "inverted"
    if spread >= flat_band:
        return "normal"
    return "flat"


def classify_rate_trend(
    series: list[tuple[date, float]], lookback_months: int = 6, threshold: float = RATE_TREND_THRESHOLD_BPS
) -> str | None:
    latest = latest_value(series)
    if latest is None:
        return None
    latest_date, latest_val = latest

    prior_val = find_value_near_date(series, latest_date - timedelta(days=30 * lookback_months), tolerance_days=20)
    if prior_val is None:
        return None

    diff = latest_val - prior_val
    if diff >= threshold:
        return "hiking"
    if diff <= -threshold:
        return "cutting"
    return "holding"


def classify_inflation_regime(
    cpi_yoy: float, low: float = INFLATION_LOW_THRESHOLD, high: float = INFLATION_HIGH_THRESHOLD
) -> str:
    if cpi_yoy < low:
        return "low"
    if cpi_yoy > high:
        return "high"
    return "moderate"
