"""Postgres storage for macro regime snapshots — new table in the shared
`market_data` database (Projects #01/#04), not a new database.
"""
import os
from contextlib import contextmanager

import psycopg2
import psycopg2.extras
from sqlalchemy import create_engine

DATABASE_URL = os.getenv("DATABASE_URL")

SCHEMA = """
CREATE TABLE IF NOT EXISTS macro_snapshots (
    id                 BIGSERIAL PRIMARY KEY,
    snapshot_date      DATE NOT NULL UNIQUE,
    fed_funds_rate     NUMERIC,
    dgs10              NUMERIC,
    dgs2               NUMERIC,
    curve_spread       NUMERIC,
    cpi_yoy            NUMERIC,
    curve_regime       TEXT,
    rate_trend         TEXT,
    inflation_regime   TEXT,
    computed_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""

_UPSERT_SQL = """
INSERT INTO macro_snapshots (
    snapshot_date, fed_funds_rate, dgs10, dgs2, curve_spread, cpi_yoy,
    curve_regime, rate_trend, inflation_regime
) VALUES (
    %(snapshot_date)s, %(fed_funds_rate)s, %(dgs10)s, %(dgs2)s, %(curve_spread)s, %(cpi_yoy)s,
    %(curve_regime)s, %(rate_trend)s, %(inflation_regime)s
)
ON CONFLICT (snapshot_date) DO UPDATE SET
    fed_funds_rate = EXCLUDED.fed_funds_rate, dgs10 = EXCLUDED.dgs10, dgs2 = EXCLUDED.dgs2,
    curve_spread = EXCLUDED.curve_spread, cpi_yoy = EXCLUDED.cpi_yoy,
    curve_regime = EXCLUDED.curve_regime, rate_trend = EXCLUDED.rate_trend,
    inflation_regime = EXCLUDED.inflation_regime, computed_at = now()
"""

_engine = None


def _get_engine():
    global _engine
    if _engine is None:
        _engine = create_engine(DATABASE_URL)
    return _engine


@contextmanager
def _conn():
    conn = psycopg2.connect(DATABASE_URL)
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_schema():
    with _conn() as conn, conn.cursor() as cur:
        cur.execute(SCHEMA)


def upsert_snapshot(row: dict):
    with _conn() as conn, conn.cursor() as cur:
        cur.execute(_UPSERT_SQL, row)


def fetch_snapshot_for_date(snapshot_date):
    with _conn() as conn, conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        cur.execute("SELECT * FROM macro_snapshots WHERE snapshot_date = %s", (snapshot_date,))
        row = cur.fetchone()
        return dict(row) if row else None


def fetch_history(limit: int = 180):
    """Most recent `limit` snapshots, oldest first — the trend chart's data."""
    import pandas as pd

    df = pd.read_sql(
        "SELECT * FROM (SELECT * FROM macro_snapshots ORDER BY snapshot_date DESC LIMIT %(limit)s) t "
        "ORDER BY snapshot_date",
        _get_engine(),
        params={"limit": limit},
    )
    numeric_cols = ["fed_funds_rate", "dgs10", "dgs2", "curve_spread", "cpi_yoy"]
    df[numeric_cols] = df[numeric_cols].astype(float)
    return df
