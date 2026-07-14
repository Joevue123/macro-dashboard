"""Full-flow integration test: FRED's HTTP layer mocked, but regime
computation, Postgres storage, and every Flask route exercised for real.
Requires a reachable Postgres at DATABASE_URL; point it at a disposable
database, not production.
"""
from datetime import date, timedelta

import psycopg2
import pytest

import app as app_module
import db
import fred_client


def _monthly_series(start_value, monthly_delta, months=14):
    today = date.today()
    series = []
    for i in range(months, 0, -1):
        d = today - timedelta(days=30 * i)
        series.append((d, start_value + monthly_delta * (months - i)))
    return series


FAKE_SERIES = {
    "fed_funds_rate": _monthly_series(5.50, -0.10),   # trending down -> "cutting"
    "dgs10": [(date.today(), 4.20)],
    "dgs2": [(date.today(), 4.35)],
    "curve_spread": [(date.today(), -0.15)],           # -> "inverted"
    "cpi": _monthly_series(300.0, 0.75),               # ~+3% YoY -> "moderate"
}


@pytest.fixture(autouse=True)
def patch_fred(monkeypatch):
    monkeypatch.setattr(fred_client, "fetch_series", lambda series_id: FAKE_SERIES[_id_to_name(series_id)])
    yield


def _id_to_name(series_id):
    return next(name for name, sid in fred_client.SERIES_IDS.items() if sid == series_id)


@pytest.fixture(autouse=True)
def clean_table():
    db.init_schema()
    with psycopg2.connect(db.DATABASE_URL) as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM macro_snapshots")
        conn.commit()
    yield


@pytest.fixture
def client():
    app_module.app.config["TESTING"] = True
    return app_module.app.test_client()


def test_health(client):
    resp = client.get("/health")
    assert resp.status_code == 200


def test_refresh_computes_and_stores_regimes(client):
    resp = client.post("/api/refresh")
    assert resp.status_code == 200
    data = resp.get_json()

    assert data["curve_regime"] == "inverted"
    assert data["rate_trend"] == "cutting"
    assert data["inflation_regime"] == "moderate"
    assert data["cpi_yoy"] == pytest.approx(3.0, abs=0.5)

    with psycopg2.connect(db.DATABASE_URL) as conn, conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM macro_snapshots")
        assert cur.fetchone()[0] == 1


def test_api_state_reuses_todays_snapshot_without_refetching(client, monkeypatch):
    client.post("/api/refresh")

    call_count = {"n": 0}
    original = fred_client.fetch_series

    def counting_fetch(series_id):
        call_count["n"] += 1
        return original(series_id)

    monkeypatch.setattr(fred_client, "fetch_series", counting_fetch)

    resp = client.get("/api/state")
    assert resp.status_code == 200
    assert call_count["n"] == 0  # reused today's stored snapshot, didn't hit FRED again


def test_dashboard_renders_regime_table_and_chart(client):
    resp = client.get("/")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "inverted" in html
    assert "cutting" in html
    assert "Macro Trend" in html


def test_refresh_always_refetches_even_with_existing_snapshot(client, monkeypatch):
    client.post("/api/refresh")

    call_count = {"n": 0}
    original = fred_client.fetch_series

    def counting_fetch(series_id):
        call_count["n"] += 1
        return original(series_id)

    monkeypatch.setattr(fred_client, "fetch_series", counting_fetch)

    client.post("/api/refresh")
    assert call_count["n"] == len(fred_client.SERIES_IDS)
