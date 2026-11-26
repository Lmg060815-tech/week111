#!/usr/bin/env python3
"""Flask frontend for the merged order data stored in dashboard.db.

Run:
    python3 app.py            ->  http://127.0.0.1:5001

The page polls /api/dashboard every 2 seconds, so it updates automatically
whenever the clean_and_merge script rewrites the SQLite database.
"""

import sqlite3
from pathlib import Path

from flask import Flask, jsonify, render_template

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "dashboard.db"

app = Flask(__name__)


def fetch_table(query):
    """Run a read-only query and return a list of dicts (empty on error)."""
    try:
        connection = sqlite3.connect("file:{}?mode=ro".format(DB_PATH), uri=True)
        connection.row_factory = sqlite3.Row
        try:
            rows = connection.execute(query).fetchall()
            return [dict(row) for row in rows]
        finally:
            connection.close()
    except sqlite3.Error:
        return []


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/dashboard")
def api_dashboard():
    """JSON payload consumed by the auto-refreshing frontend."""
    orders = fetch_table("SELECT * FROM merged_orders ORDER BY order_id")
    summary = fetch_table("SELECT * FROM region_summary ORDER BY region")
    return jsonify({
        "orders": orders,
        "summary": summary,
        "count": len(orders),
    })


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5001, debug=True)
