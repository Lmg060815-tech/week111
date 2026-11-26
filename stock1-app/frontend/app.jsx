const { useEffect, useRef, useState } = React;

const RANGES = [
  ["5d", "Last 5 days"],
  ["1mo", "Last month"],
  ["3mo", "Last 3 months"],
  ["6mo", "Last 6 months"],
  ["1y", "Last year"],
  ["2y", "Last 2 years"],
  ["all", "All available"],
];

const SYMBOLS = { USD: "$", EUR: "€", GBP: "£", JPY: "¥", HKD: "HK$", CNY: "¥" };

const money = (value, currency) =>
  (SYMBOLS[currency] || (currency ? currency + " " : "")) + value.toFixed(2);

const signed = (value) => (value > 0 ? "+" : "") + value.toFixed(2);

function useStock() {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(false);

  async function load(symbol, range) {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(
        "/api/stock?symbol=" + encodeURIComponent(symbol) + "&range=" + range
      );
      const body = await res.json();
      if (!res.ok) throw new Error(body.error || "Request failed (" + res.status + ")");
      setData(body);
    } catch (err) {
      setData(null);
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  return { data, error, loading, load };
}

/** Track the rendered width of an element so the SVG can draw in real pixels. */
function useWidth() {
  const ref = useRef(null);
  const [width, setWidth] = useState(720);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const update = () => setWidth(el.clientWidth || 720);
    update();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(update);
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  return [ref, width];
}

const fmtPrice = (value) => value.toFixed(2);

function CandleChart({ history }) {
  const [ref, width] = useWidth();

  const PAD_L = 4;
  const PAD_T = 14;
  const PAD_B = 4;
  const AXIS_W = 56; // right-hand gutter for the price labels
  const HEIGHT = 320;

  const plotW = Math.max(width - PAD_L - AXIS_W, 40);
  const plotH = HEIGHT - PAD_T - PAD_B;

  // Fall back to the close when a provider gave us no open/high/low.
  const highs = history.map((d) => (d.high == null ? d.close : d.high));
  const lows = history.map((d) => (d.low == null ? d.close : d.low));
  const max = Math.max(...highs);
  const min = Math.min(...lows);
  const span = max - min || 1;

  const y = (value) => PAD_T + (1 - (value - min) / span) * plotH;
  const slot = plotW / history.length;
  const bodyW = Math.max(1, Math.min(slot * 0.68, 14));
  const centre = (i) => PAD_L + slot * (i + 0.5);

  return (
    <div className="chart" ref={ref}>
      <svg width={width} height={HEIGHT}>
        {[0, 0.25, 0.5, 0.75, 1].map((step) => {
          const value = min + step * span;
          return (
            <g className="grid" key={step}>
              <line x1={PAD_L} x2={PAD_L + plotW} y1={y(value)} y2={y(value)} />
              <text x={PAD_L + plotW + 6} y={y(value) + 3.5}>
                {fmtPrice(value)}
              </text>
            </g>
          );
        })}

        {history.map((day, i) => {
          const open = day.open == null ? day.close : day.open;
          const high = day.high == null ? day.close : day.high;
          const low = day.low == null ? day.close : day.low;
          const x = centre(i);
          return (
            <g className={"candle " + (day.close >= open ? "up" : "down")} key={day.date}>
              <line className="wick" x1={x} x2={x} y1={y(high)} y2={y(low)} />
              <rect
                className="body"
                x={x - bodyW / 2}
                y={y(Math.max(open, day.close))}
                width={bodyW}
                height={Math.max(Math.abs(y(open) - y(day.close)), 1)}
              />
            </g>
          );
        })}
      </svg>
      <div className="axis">
        <span>{history[0].date}</span>
        <span>{history[history.length - 1].date}</span>
      </div>
    </div>
  );
}

function PriceTable({ history, currency }) {
  // Every daily price we fetched, newest first.
  const rows = history.slice().reverse();
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Date</th>
            <th>Close</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.date}>
              <td>{row.date}</td>
              <td>{money(row.close, currency)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function App() {
  const [symbol, setSymbol] = useState("AAPL");
  const [range, setRange] = useState("1mo");
  const { data, error, loading, load } = useStock();

  useEffect(() => {
    load("AAPL", "1mo");
  }, []);

  const onSubmit = (event) => {
    event.preventDefault();
    load(symbol.trim().toUpperCase(), range);
  };

  const trend = data && data.change >= 0 ? "up" : "down";

  return (
    <div className="page">
      <header>
        <h1>stock1-app</h1>
        <p>Enter a stock symbol to see its daily price from Nasdaq.</p>
      </header>

      <form onSubmit={onSubmit}>
        <input
          value={symbol}
          onChange={(e) => setSymbol(e.target.value)}
          placeholder="e.g. AAPL"
          aria-label="Stock symbol"
        />
        <select value={range} onChange={(e) => setRange(e.target.value)} aria-label="Range">
          {RANGES.map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
        <button type="submit" disabled={loading || !symbol.trim()}>
          {loading ? "Loading…" : "Get price"}
        </button>
      </form>

      {error && <div className="error">{error}</div>}
      {loading && !data && <div className="state">Loading…</div>}

      {data && (
        <>
          <section className="card">
            <div className="quote">
              <div>
                <div className="symbol">{data.symbol}</div>
                <div className="meta">
                  {data.name}
                  {data.exchange ? " · " + data.exchange : ""}
                  {data.source ? " · via " + data.source : ""}
                </div>
              </div>
              <div>
                <div className="price">{money(data.price, data.currency)}</div>
                <div className={"change " + trend}>
                  {signed(data.change)} ({signed(data.changePercent)}%)
                </div>
              </div>
            </div>
            <CandleChart history={data.history} />
          </section>

          <section className="card">
            <header>
              <h2>All daily closes</h2>
              <p>
                {data.history.length} trading days · previous close{" "}
                {money(data.previousClose, data.currency)}
              </p>
            </header>
            <PriceTable history={data.history} currency={data.currency} />
          </section>
        </>
      )}
    </div>
  );
}

ReactDOM.createRoot(document.getElementById("root")).render(<App />);
