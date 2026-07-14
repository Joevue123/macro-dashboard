"""Flask dashboard: current macro regime (Fed funds rate, yield curve, CPI)
plus a Plotly trend chart, backed by FRED and a Postgres snapshot history.
"""
import os
from datetime import date

import plotly.graph_objects as go
from dotenv import load_dotenv
from flask import Flask, jsonify

load_dotenv()

import db
import fred_client
import macro

app = Flask(__name__)


def refresh_snapshot() -> dict:
    """Fetches every tracked series fresh from FRED, computes regime
    classifications, and upserts today's row — always does the fetch,
    regardless of whether today's row already exists (see
    get_or_refresh_snapshot for the caching wrapper used by the routes).
    """
    series = {name: fred_client.fetch_series(series_id) for name, series_id in fred_client.SERIES_IDS.items()}

    fed_funds_latest = macro.latest_value(series["fed_funds_rate"])
    dgs10_latest = macro.latest_value(series["dgs10"])
    dgs2_latest = macro.latest_value(series["dgs2"])
    curve_latest = macro.latest_value(series["curve_spread"])
    cpi_yoy = macro.compute_yoy_change(series["cpi"])

    row = {
        "snapshot_date": date.today(),
        "fed_funds_rate": fed_funds_latest[1] if fed_funds_latest else None,
        "dgs10": dgs10_latest[1] if dgs10_latest else None,
        "dgs2": dgs2_latest[1] if dgs2_latest else None,
        "curve_spread": curve_latest[1] if curve_latest else None,
        "cpi_yoy": cpi_yoy,
        "curve_regime": macro.classify_curve_regime(curve_latest[1]) if curve_latest else None,
        "rate_trend": macro.classify_rate_trend(series["fed_funds_rate"]),
        "inflation_regime": macro.classify_inflation_regime(cpi_yoy) if cpi_yoy is not None else None,
    }

    db.init_schema()
    db.upsert_snapshot(row)
    return row


def get_or_refresh_snapshot() -> dict:
    """Macro data moves slowly (monthly CPI, daily-at-most yields) — reuse
    today's already-computed snapshot if one exists rather than re-hitting
    FRED on every page load.
    """
    db.init_schema()
    existing = db.fetch_snapshot_for_date(date.today())
    if existing:
        return existing
    return refresh_snapshot()


@app.route("/health")
def health():
    return jsonify({"status": "healthy"})


@app.route("/api/state")
def api_state():
    return jsonify(get_or_refresh_snapshot())


@app.route("/api/refresh", methods=["POST"])
def api_refresh():
    return jsonify(refresh_snapshot())


def _trend_chart_html(history_df) -> str:
    if history_df.empty:
        return "<p>No history yet.</p>"

    fig = go.Figure()
    fig.add_trace(go.Scatter(x=history_df["snapshot_date"], y=history_df["curve_spread"],
                              name="10Y-2Y Spread", line=dict(color="#00ffcc")))
    fig.add_trace(go.Scatter(x=history_df["snapshot_date"], y=history_df["cpi_yoy"],
                              name="CPI YoY %", yaxis="y2", line=dict(color="#ff8844")))
    fig.update_layout(
        title="Macro Trend",
        height=420,
        yaxis=dict(title="Curve Spread (pp)"),
        yaxis2=dict(title="CPI YoY (%)", overlaying="y", side="right"),
        legend=dict(orientation="h"),
        margin=dict(l=60, r=60, t=40, b=40),
    )
    return fig.to_html(full_html=False, include_plotlyjs="cdn")


@app.route("/")
def dashboard():
    snapshot = get_or_refresh_snapshot()
    history = db.fetch_history()
    chart_html = _trend_chart_html(history)

    def fmt(v, suffix=""):
        return f"{v:.2f}{suffix}" if v is not None else "n/a"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>Macro Dashboard</title>
<style>
  body {{ background:#0a0a0a; color:#ccc; font-family:monospace; padding:20px; }}
  h1 {{ color:#00ffcc; font-size:1.1rem; }}
  h2 {{ color:#888; font-size:.85rem; text-transform:uppercase; margin-top:24px; }}
  table {{ border-collapse:collapse; margin-top:8px; }}
  td, th {{ border:1px solid #333; padding:6px 14px; text-align:left; font-size:.85rem; }}
</style>
</head>
<body>
<h1>Macro Regime Dashboard — {snapshot['snapshot_date']}</h1>
<table>
<tr><th>Metric</th><th>Value</th><th>Regime</th></tr>
<tr><td>Fed Funds Rate</td><td>{fmt(snapshot['fed_funds_rate'], '%')}</td><td>{snapshot['rate_trend'] or 'n/a'}</td></tr>
<tr><td>10Y-2Y Spread</td><td>{fmt(snapshot['curve_spread'], 'pp')}</td><td>{snapshot['curve_regime'] or 'n/a'}</td></tr>
<tr><td>CPI YoY</td><td>{fmt(snapshot['cpi_yoy'], '%')}</td><td>{snapshot['inflation_regime'] or 'n/a'}</td></tr>
<tr><td>10Y Yield</td><td>{fmt(snapshot['dgs10'], '%')}</td><td></td></tr>
<tr><td>2Y Yield</td><td>{fmt(snapshot['dgs2'], '%')}</td><td></td></tr>
</table>
<h2>Trend</h2>
{chart_html}
</body>
</html>"""


if __name__ == "__main__":
    from waitress import serve

    serve(app, host="0.0.0.0", port=int(os.getenv("PORT", 5000)))
