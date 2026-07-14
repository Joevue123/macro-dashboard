"""Offline tests for macro.py — no network or database needed."""
from datetime import date

import pytest

import macro


def _series(pairs: list[tuple[str, float]]) -> list[tuple[date, float]]:
    return [(date.fromisoformat(d), v) for d, v in pairs]


# --- find_value_near_date / latest_value ---

def test_find_value_near_date_picks_closest_within_tolerance():
    series = _series([("2025-01-01", 100.0), ("2025-06-01", 110.0), ("2025-07-01", 115.0)])
    assert macro.find_value_near_date(series, date(2025, 6, 15)) == 110.0


def test_find_value_near_date_none_outside_tolerance():
    series = _series([("2025-01-01", 100.0)])
    assert macro.find_value_near_date(series, date(2026, 1, 1), tolerance_days=45) is None


def test_latest_value_picks_max_date():
    series = _series([("2025-01-01", 100.0), ("2025-06-01", 110.0)])
    assert macro.latest_value(series) == (date(2025, 6, 1), 110.0)


def test_latest_value_none_on_empty_series():
    assert macro.latest_value([]) is None


# --- compute_yoy_change ---

def test_yoy_change_computed_correctly():
    series = _series([("2025-01-15", 300.0), ("2026-01-15", 309.0)])
    assert macro.compute_yoy_change(series) == pytest.approx(3.0)


def test_yoy_change_none_without_a_year_ago_point():
    series = _series([("2026-01-15", 309.0)])
    assert macro.compute_yoy_change(series) is None


def test_yoy_change_none_on_empty_series():
    assert macro.compute_yoy_change([]) is None


# --- classify_curve_regime ---

def test_curve_regime_inverted():
    assert macro.classify_curve_regime(-0.50) == "inverted"


def test_curve_regime_normal():
    assert macro.classify_curve_regime(0.75) == "normal"


def test_curve_regime_flat_near_zero_positive():
    assert macro.classify_curve_regime(0.05) == "flat"


def test_curve_regime_flat_near_zero_negative():
    assert macro.classify_curve_regime(-0.05) == "flat"


def test_curve_regime_boundary_is_inclusive_of_normal():
    assert macro.classify_curve_regime(0.10) == "normal"
    assert macro.classify_curve_regime(-0.10) == "inverted"


# --- classify_rate_trend ---

def test_rate_trend_hiking():
    series = _series([("2025-01-01", 4.50), ("2025-07-01", 5.00)])
    assert macro.classify_rate_trend(series, lookback_months=6) == "hiking"


def test_rate_trend_cutting():
    series = _series([("2025-01-01", 5.00), ("2025-07-01", 4.50)])
    assert macro.classify_rate_trend(series, lookback_months=6) == "cutting"


def test_rate_trend_holding():
    series = _series([("2025-01-01", 5.00), ("2025-07-01", 5.05)])
    assert macro.classify_rate_trend(series, lookback_months=6) == "holding"


def test_rate_trend_none_without_enough_history():
    series = _series([("2025-07-01", 5.00)])
    assert macro.classify_rate_trend(series, lookback_months=6) is None


# --- classify_inflation_regime ---

def test_inflation_regime_low():
    assert macro.classify_inflation_regime(1.5) == "low"


def test_inflation_regime_moderate():
    assert macro.classify_inflation_regime(3.0) == "moderate"


def test_inflation_regime_high():
    assert macro.classify_inflation_regime(5.0) == "high"
