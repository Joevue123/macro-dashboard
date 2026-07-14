# Macro Dashboard (Fed, CPI, Yields)

Pulls Fed funds rate, the 10Y and 2Y Treasury yields (plus FRED's own pre-computed 10Y-2Y spread),
and headline CPI from FRED into a single regime dashboard. Equity signals don't exist in a
vacuum — a rate-shock or inverted-curve regime changes which setups actually work.

Reports three **independent** regime dimensions rather than forcing them into one contrived
composite score: yield curve shape (inverted/flat/normal), rate trend (hiking/cutting/holding),
and inflation level (low/moderate/high).

**Requires a free FRED API key** (register at https://fred.stlouisfed.org/docs/api/api_key.html)
— FRED itself is free and public, but every request needs a personal key; there's no shared demo
key.

## Setup

```bash
cp .env.example .env   # fill in DATABASE_URL, FRED_API_KEY
pip install -r requirements-dev.txt
```

## Usage

```bash
docker build -t macro-dashboard .
docker run --rm -p 5000:5000 --network spx-scanner_default --env-file .env macro-dashboard
```

Open `http://localhost:5000/` for the dashboard. `GET /api/state` returns the same data as JSON,
reusing today's already-computed snapshot rather than re-hitting FRED on every request — macro
data moves slowly (CPI is monthly), so there's no reason to refetch more than once a day.
`POST /api/refresh` forces a fresh pull regardless of whether today's snapshot already exists.

## How it works

1. **Fetch** (`fred_client.py`) — one call per series (`FEDFUNDS`, `DGS10`, `DGS2`, `T10Y2Y`,
   `CPIAUCSL`); FRED represents a missing observation (e.g. a market holiday) as the literal
   string `"."`, which is dropped rather than passed through as unparseable data.
2. **Classify** (`macro.py`) — pure logic, no network:
   - `compute_yoy_change` — CPI's percentage change vs. the observation closest to 12 months
     before the latest one (monthly data rarely lands on an exact same-day-last-year match)
   - `classify_curve_regime` — inverted (spread ≤ -0.10pp), normal (≥ +0.10pp), or flat between
   - `classify_rate_trend` — hiking/cutting/holding based on the Fed funds rate's move over the
     trailing 6 months (default), vs. a 25bp threshold
   - `classify_inflation_regime` — low (<2%), high (>4%), or moderate — thresholds centered on
     the Fed's ~2% target
3. **Store** (`db.py`) — one row per day in `macro_snapshots`, upserted so re-running the same
   day doesn't duplicate.
4. **Dashboard** (`app.py`) — Flask + Plotly: a regime summary table plus a dual-axis trend chart
   (curve spread vs. CPI YoY) over the stored history.

## Schema

```sql
CREATE TABLE macro_snapshots (
    id BIGSERIAL PRIMARY KEY, snapshot_date DATE NOT NULL UNIQUE,
    fed_funds_rate NUMERIC, dgs10 NUMERIC, dgs2 NUMERIC, curve_spread NUMERIC, cpi_yoy NUMERIC,
    curve_regime TEXT, rate_trend TEXT, inflation_regime TEXT,
    computed_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
```
Created automatically on first run via `db.init_schema()`.

## Tests

```bash
pytest tests/ -v
```

- `test_macro.py` — pure logic, no network/DB: YoY calculation, curve/rate/inflation regime
  boundaries, and the near-date lookup helper both use.
- `test_app.py` — full flow with FRED mocked and a real Postgres at `DATABASE_URL` (point it at a
  disposable database, not production): regime computation end-to-end through the Flask test
  client, same-day snapshot reuse (confirms `/api/state` doesn't re-hit FRED), and `/api/refresh`
  always re-fetching regardless of an existing snapshot.

## Notes

- `CURVE_FLAT_BAND`, `RATE_TREND_THRESHOLD_BPS`, and the inflation low/high thresholds are all in
  `macro.py` — tune them if you want tighter or looser regime boundaries.
- The dashboard route itself triggers the same-day-cached refresh (no separate cron job needed,
  unlike Project #08) — visiting `/` is enough to keep data current.
