#!/usr/bin/env python3
"""stock1-app - look up daily stock prices for a symbol.

Run:
    python3 server.py        ->  http://127.0.0.1:8001

The browser cannot call Yahoo Finance directly (CORS), so this small Python
server fetches the data for it. Standard library only - no dependencies.

Data sources, in order:
  1. Nasdaq         (api.nasdaq.com) - the primary source.
  2. Yahoo Finance  (v8/finance/chart) - fallback, used when Nasdaq is
                    unreachable. Note that Yahoo blocks some networks and
                    regions outright with HTTP 403.
"""

import json
import os
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from http.server import HTTPServer, SimpleHTTPRequestHandler
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = BASE_DIR / "frontend"
HOST, PORT = "0.0.0.0", 8002

# Override with YAHOO_BASE_URL if you need to reach Yahoo through a proxy.
YAHOO_BASE_URL = os.environ.get(
    "YAHOO_BASE_URL", "https://query1.finance.yahoo.com"
).rstrip("/")
NASDAQ_BASE_URL = "https://api.nasdaq.com"

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

# AAPL, BRK-B, 7203.T, ^GSPC ...
SYMBOL_RE = re.compile(r"^[A-Za-z0-9.^=-]{1,15}$")

# range -> how many calendar days back the request should reach.
RANGES = {"5d": 7, "1mo": 31, "3mo": 92, "6mo": 183, "1y": 366, "2y": 731, "all": 3660}

# Nasdaq truncates its response to `limit` rows, so ask for plenty. An "all"
# request is roughly 2,500 trading days - Nasdaq keeps about the last 10 years.
NASDAQ_MAX_ROWS = 5000

# Yahoo takes a named range rather than an explicit date window.
YAHOO_RANGES = {"all": "max"}

# Yahoo blocks some networks/IPs outright (HTTP 403). Once that happens, skip it
# for a while so every request does not pay the timeout again.
YAHOO_COOLDOWN = 600
_yahoo_blocked_until = 0.0


class StockError(Exception):
    """A problem we can explain to the user."""

    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


# --------------------------------------------------------------------------
# HTTP helpers
# --------------------------------------------------------------------------


def get_json(url, headers=None, accept="application/json"):
    """GET a URL and decode the JSON body."""
    request = urllib.request.Request(
        url, headers=dict({"User-Agent": USER_AGENT, "Accept": accept}, **(headers or {}))
    )
    try:
        return _read_json(request, None)
    except urllib.error.URLError as exc:
        # Some Python installs (e.g. python.org on macOS) ship without a CA
        # bundle. Retry once without verification so the app still works.
        if not isinstance(exc.reason, ssl.SSLCertVerificationError):
            raise
        print("WARNING: no CA bundle found - skipping TLS verification.")
        return _read_json(request, ssl._create_unverified_context())


def _read_json(request, context):
    with urllib.request.urlopen(request, timeout=15, context=context) as response:
        return json.loads(response.read().decode("utf-8"))


def clean_number(text):
    """'$229.87' / '1,234.5' -> float, or None."""
    try:
        return float(re.sub(r"[^0-9.\-]", "", str(text)))
    except (TypeError, ValueError):
        return None


def clean_name(name):
    """'Apple Inc. Common Stock' -> 'Apple Inc.'"""
    return re.sub(
        r"\s+(Common Stock|Class [A-Z].*|Ordinary Shares.*|American Depositary Shares.*)$",
        "",
        name or "",
    ).strip()


def build_quote(symbol, name, currency, exchange, source, history, price=None):
    """Assemble the response payload shared by every provider."""
    if not history:
        raise StockError("No daily prices available for '{}'.".format(symbol), status=404)

    price = price if price is not None else history[-1]["close"]
    previous = history[-2]["close"] if len(history) > 1 else price
    change = price - previous

    return {
        "symbol": symbol,
        "name": name or symbol,
        "currency": currency or "",
        "exchange": exchange or "",
        "source": source,
        "price": round(price, 4),
        "previousClose": round(previous, 4),
        "change": round(change, 4),
        "changePercent": round(change / previous * 100, 2) if previous else 0.0,
        "history": history,
    }


# --------------------------------------------------------------------------
# Provider 2: Yahoo Finance (fallback)
# --------------------------------------------------------------------------


def fetch_yahoo(symbol, range_):
    global _yahoo_blocked_until

    if time.time() < _yahoo_blocked_until:
        raise StockError("Yahoo Finance is refused on this network.", status=403)

    url = "{}/v8/finance/chart/{}?range={}&interval=1d".format(
        YAHOO_BASE_URL, urllib.parse.quote(symbol), YAHOO_RANGES.get(range_, range_)
    )

    try:
        payload = get_json(url)
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            _yahoo_blocked_until = time.time() + YAHOO_COOLDOWN
        raise

    chart = payload.get("chart") or {}
    results = chart.get("result") or []
    if not results:
        detail = (chart.get("error") or {}).get("description")
        raise StockError(detail or "No data found for '{}'.".format(symbol), status=404)

    result = results[0]
    meta = result.get("meta") or {}
    timestamps = result.get("timestamp") or []
    quote = (result.get("indicators") or {}).get("quote") or [{}]
    series = {key: quote[0].get(key) or [] for key in ("open", "high", "low", "close")}

    def at(key, index):
        """Yahoo pads its arrays with nulls; tolerate missing/short series."""
        values = series[key]
        if index >= len(values):
            return None
        value = values[index]
        return round(value, 4) if value is not None else None

    history = [
        {
            "date": datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d"),
            "open": at("open", i),
            "high": at("high", i),
            "low": at("low", i),
            "close": round(close, 4),
        }
        for i, (ts, close) in enumerate(zip(timestamps, series["close"]))
        if close is not None
    ]

    return build_quote(
        symbol=meta.get("symbol") or symbol,
        name=meta.get("longName") or meta.get("shortName"),
        currency=meta.get("currency"),
        exchange=meta.get("fullExchangeName") or meta.get("exchangeName"),
        source="Yahoo Finance",
        history=history,
        price=meta.get("regularMarketPrice"),
    )


# --------------------------------------------------------------------------
# Provider 1: Nasdaq (primary)
# --------------------------------------------------------------------------


def company_name(symbol):
    """Best effort - Nasdaq's historical endpoint has no company name."""
    try:
        payload = get_json(
            "{}/api/quote/{}/info?assetclass=stocks".format(
                NASDAQ_BASE_URL, urllib.parse.quote(symbol)
            ),
            headers={"Accept-Language": "en-US,en;q=0.9"},
        )
        return clean_name((payload.get("data") or {}).get("companyName")) or symbol
    except Exception:
        return symbol


def fetch_nasdaq(symbol, range_):
    today = datetime.now(timezone.utc).date()
    start = today - timedelta(days=RANGES.get(range_, 31))
    url = "{}/api/quote/{}/historical?assetclass=stocks&fromdate={}&todate={}&limit={}".format(
        NASDAQ_BASE_URL, urllib.parse.quote(symbol), start, today, NASDAQ_MAX_ROWS
    )

    payload = get_json(
        url, headers={"Accept-Language": "en-US,en;q=0.9"}, accept="application/json"
    )
    data = payload.get("data") or {}
    table = data.get("tradesTable") or {}
    rows = table.get("rows") or []
    if not rows:
        raise StockError("No data found for '{}'.".format(symbol), status=404)

    history = []
    for row in reversed(rows):  # Nasdaq returns newest first
        close = clean_number(row.get("close"))
        try:
            date = datetime.strptime(row.get("date", ""), "%m/%d/%Y").strftime("%Y-%m-%d")
        except ValueError:
            continue
        if close is None:
            continue
        opens = clean_number(row.get("open"))
        highs = clean_number(row.get("high"))
        lows = clean_number(row.get("low"))
        history.append(
            {
                "date": date,
                "open": round(opens, 4) if opens is not None else None,
                "high": round(highs, 4) if highs is not None else None,
                "low": round(lows, 4) if lows is not None else None,
                "close": round(close, 4),
            }
        )

    return build_quote(
        symbol=data.get("symbol") or symbol,
        name=company_name(symbol),
        currency="USD",
        exchange="Nasdaq",
        source="Nasdaq",
        history=history,
    )


# Order matters: the first provider that succeeds wins.
PROVIDERS = (fetch_nasdaq, fetch_yahoo)


# --------------------------------------------------------------------------
# Orchestration
# --------------------------------------------------------------------------


def fetch_stock(symbol, range_):
    """Try each provider in order and return the first successful quote."""
    problems = []

    for provider in PROVIDERS:
        try:
            quote = provider(symbol, range_)
            quote["range"] = range_
            return quote
        except StockError as exc:
            if exc.status == 404:
                raise  # the symbol itself is unknown - no point trying others
            problems.append("{}: {}".format(provider.__name__, exc))
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                raise StockError("No data found for '{}'.".format(symbol), status=404)
            problems.append("{}: HTTP {}".format(provider.__name__, exc.code))
        except urllib.error.URLError as exc:
            problems.append("{}: {}".format(provider.__name__, exc.reason))
        except Exception as exc:  # unexpected format change upstream
            problems.append("{}: {}".format(provider.__name__, exc))

    raise StockError(
        "Could not fetch prices for '{}'. ".format(symbol) + " | ".join(problems),
        status=502,
    )


# --------------------------------------------------------------------------
# HTTP server
# --------------------------------------------------------------------------


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(FRONTEND_DIR), **kwargs)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/api/stock":
            self.handle_stock(urllib.parse.parse_qs(parsed.query))
            return
        super().do_GET()

    def handle_stock(self, params):
        symbol = (params.get("symbol") or [""])[0].strip().upper()
        range_ = (params.get("range") or ["1mo"])[0]
        if range_ not in RANGES:
            range_ = "1mo"

        try:
            if not symbol:
                raise StockError("Enter a stock symbol, for example AAPL.")
            if not SYMBOL_RE.match(symbol):
                raise StockError("'{}' is not a valid stock symbol.".format(symbol))
            self.send_json(200, fetch_stock(symbol, range_))
        except StockError as exc:
            self.send_json(exc.status, {"error": str(exc)})
        except Exception as exc:  # pragma: no cover - safety net
            self.send_json(500, {"error": "Unexpected error: {}".format(exc)})

    def send_json(self, status, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    print("stock1-app running at http://{}:{}".format(HOST, PORT))
    HTTPServer((HOST, PORT), Handler).serve_forever()
