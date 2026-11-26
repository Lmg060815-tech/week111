# Sales Dashboard

A small dashboard showing **monthly sales**, **top products**, and **customer demographics**.

- **Backend:** Python 3 (`server.py`) — standard library only, no dependencies to install.
- **Frontend:** React 18 loaded from a CDN, compiled in the browser by Babel — no build step, no `npm install`.

## Requirements

- Python 3.7 or newer
- An internet connection in the browser (React is loaded from a CDN)

## Run

```bash
python3 server.py
```

Then open <http://127.0.0.1:8000>.

Stop the server with `Ctrl+C`.

## Project structure

```
dashboard/
├── server.py              # JSON API + static file server
├── README.md
└── frontend/
    ├── index.html         # HTML shell, loads React + Babel from CDN
    ├── app.jsx            # React components (JSX, compiled in the browser)
    └── styles.css         # Styling
```

## API

One endpoint returns everything the dashboard needs:

```
GET /api/dashboard
```

```jsonc
{
  "summary": {
    "revenue": 616769,
    "orders": 7207,
    "customers": 11060,
    "avgOrder": 85.58
  },
  "monthlySales": [
    { "month": "Jan", "revenue": 41503, "orders": 467 }
    // ... one entry per month
  ],
  "topProducts": [
    { "name": "Wireless Earbuds", "revenue": 98000, "units": 1500 }
    // ... sorted by revenue, descending
  ],
  "demographics": {
    "age": [
      { "group": "18-24", "customers": 1240 }
      // ...
    ],
    "gender": [
      { "label": "Female", "value": 53 }
      // ...
    ]
  }
}
```

The data is sample data, generated in `build_dashboard()` with a fixed random seed so it is the same on every start.

## Using real data

Replace the body of `build_dashboard()` in `server.py` with your own query (SQL, CSV, API…) as long as it returns the JSON shape above. Nothing on the frontend needs to change.

## Exporting data

The **Export CSV** button in the header downloads `sales-dashboard.csv`, containing every section
of the dashboard (summary, monthly sales, top products, age and gender breakdowns) separated by
blank lines. It is generated in the browser from the data already loaded — no extra request.

## Notes

- Charts are plain `<div>` bars scaled with percentages — there is no charting library.
- `index.html` loads React from unpkg. To work offline, download `react`, `react-dom`, and `@babel/standalone` into `frontend/vendor/` and update the `<script>` tags.

## CI/CD

Two GitHub Actions workflows live in `.github/workflows/`. The project has no dependencies and no build step, so both workflows only need Python and `curl`.

### CI — `.github/workflows/ci.yml`

Runs on pushes and pull requests to `main`/`master`, on manual dispatch, and as a reusable workflow (`workflow_call`) for the CD gate.

- Checks out the code and sets up Python 3.10–3.13 (matrix, failures do not cancel other versions).
- Compiles both `server.py` files to catch syntax errors.
- Starts each server locally and smoke-tests it:
  - `GET /api/dashboard` returns the expected JSON shape with 12 monthly entries.
  - `GET /` serves the frontend shell for both apps.
  - `GET /api/stock?symbol=` returns HTTP 400 with a JSON error (no external API calls, so the check is deterministic).

To reproduce the checks locally:

```bash
python3 -m compileall -q server.py stock1-app/server.py
python3 server.py &                    # then curl http://127.0.0.1:8000/api/dashboard
(cd stock1-app && python3 server.py &) # then curl http://127.0.0.1:8002/
```

### CD — `.github/workflows/cd.yml`

Runs on pushes to `main`/`master`, on `v*` tags, and on manual dispatch.

1. Calls the CI workflow first; packaging only runs if CI passes.
2. Creates `sales-dashboard.zip` and `stock1-app.zip` and uploads them as the `app-packages` artifact (30-day retention).
3. On a `v*` tag (for example `v1.0.0`), publishes a GitHub Release with both archives and auto-generated release notes. Pushing a regular commit to `main` only builds the artifacts.

The release step uses `softprops/action-gh-release@v2` and requires `contents: write` permission, which the workflow declares.

## Order data pipeline & Flask dashboard

A second, independent feature that cleans the order/customer CSV files in `data/`, merges them into `dashboard.db`, and displays the result in a Flask app.

### Files

- `data/orders.csv` — `order_id, customer_id, amount, currency`
- `data/customers.csv` — `customer_id, customer_name, region`
- `clean_and_merge.py` — deduplicates both files, converts `amount` to `amount_cny` (USD 6.9, EUR 7.5, CNY 1.0, JPY 0.05), joins on `customer_id`, and writes `merged_orders` and `region_summary` tables to `dashboard.db`
- `app.py` + `templates/index.html` — Flask frontend showing the merged orders and the average CNY amount per region; the page polls `/api/dashboard` every 2 seconds so it updates when the database changes
- `requirements.txt` — pandas and Flask (`sqlite3` is in the Python standard library)

### Run locally

```bash
pip install -r requirements.txt
python3 clean_and_merge.py   # regenerate dashboard.db
python3 app.py               # open http://127.0.0.1:5001
```

### Data pipeline workflow — `.github/workflows/data-pipeline.yml`

Triggers on any push that changes a file under `data/` (plus manual dispatch). It sets up Python 3.11, installs `requirements.txt`, runs `clean_and_merge.py`, and commits the regenerated `dashboard.db` back to the repository. It uses `contents: write` permission so the bot can push that commit.

Because the workflow only watches `data/**`, committing `dashboard.db` does not trigger it again.
