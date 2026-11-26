#!/usr/bin/env python3
"""Dashboard backend: serves the JSON API and the static React frontend.

Zero dependencies - runs with the Python standard library only.
    python3 server.py
"""

import json
import random
from http.server import HTTPServer, SimpleHTTPRequestHandler
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = BASE_DIR / "frontend"
HOST, PORT = "127.0.0.1", 8000

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
          "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
PRODUCTS = ["Wireless Earbuds", "Smart Watch", "Laptop Stand",
            "Mechanical Keyboard", "USB-C Hub", "Headphones"]
AGE_GROUPS = ["18-24", "25-34", "35-44", "45-54", "55+"]
AGE_COUNTS = [1240, 3860, 3120, 1980, 860]


def build_dashboard():
    """Generate a deterministic sample dataset."""
    rng = random.Random(7)

    monthly = []
    revenue = 42000
    for month in MONTHS:
        revenue = int(revenue * rng.uniform(0.92, 1.15) + rng.randint(-1500, 3000))
        monthly.append({
            "month": month,
            "revenue": revenue,
            "orders": int(revenue / rng.uniform(75, 110)),
        })

    products = []
    for name, value in zip(PRODUCTS, [98000, 76000, 54000, 41000, 33000, 27000]):
        products.append({
            "name": name,
            "revenue": value + rng.randint(-4000, 4000),
            "units": int(value / rng.uniform(30, 90)),
        })
    products.sort(key=lambda p: p["revenue"], reverse=True)

    total_revenue = sum(m["revenue"] for m in monthly)
    total_orders = sum(m["orders"] for m in monthly)

    return {
        "summary": {
            "revenue": total_revenue,
            "orders": total_orders,
            "customers": sum(AGE_COUNTS),
            "avgOrder": round(total_revenue / total_orders, 2),
        },
        "monthlySales": monthly,
        "topProducts": products,
        "demographics": {
            "age": [{"group": g, "customers": n}
                    for g, n in zip(AGE_GROUPS, AGE_COUNTS)],
            "gender": [
                {"label": "Female", "value": 53},
                {"label": "Male", "value": 42},
                {"label": "Other", "value": 5},
            ],
        },
    }


DATA = build_dashboard()


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(FRONTEND_DIR), **kwargs)

    def do_GET(self):
        if self.path.split("?")[0] == "/api/dashboard":
            body = json.dumps(DATA).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        super().do_GET()


if __name__ == "__main__":
    print(f"Dashboard running at http://{HOST}:{PORT}")
    HTTPServer((HOST, PORT), Handler).serve_forever()
