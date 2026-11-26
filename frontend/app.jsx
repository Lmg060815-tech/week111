const { useEffect, useState } = React;

const money = (n) => "$" + Math.round(n).toLocaleString("en-US");

// --- CSV export -------------------------------------------------------------

// Quote a cell only when it contains a comma, quote or newline.
const csvCell = (value) => {
  const text = String(value);
  return /[",\n\r]/.test(text) ? '"' + text.replace(/"/g, '""') + '"' : text;
};

const csvRows = (rows) => rows.map((row) => row.map(csvCell).join(",")).join("\r\n");

function buildCsv(data) {
  const { summary, monthlySales, topProducts, demographics } = data;
  const totalGender = demographics.gender.reduce((sum, g) => sum + g.value, 0);

  const blocks = [
    [
      ["Summary"],
      ["Metric", "Value"],
      ["Total revenue", summary.revenue],
      ["Orders", summary.orders],
      ["Customers", summary.customers],
      ["Avg. order value", summary.avgOrder],
    ],
    [
      ["Monthly sales"],
      ["Month", "Revenue", "Orders"],
      ...monthlySales.map((m) => [m.month, m.revenue, m.orders]),
    ],
    [
      ["Top products"],
      ["Product", "Revenue", "Units"],
      ...topProducts.map((p) => [p.name, p.revenue, p.units]),
    ],
    [
      ["Customers by age"],
      ["Age group", "Customers"],
      ...demographics.age.map((a) => [a.group, a.customers]),
    ],
    [
      ["Customers by gender"],
      ["Gender", "Share (%)"],
      ...demographics.gender.map((g) => [
        g.label,
        Math.round((g.value / totalGender) * 100),
      ]),
    ],
  ];

  return blocks.map(csvRows).join("\r\n\r\n");
}

function downloadCsv(data) {
  // The BOM makes Excel open the file as UTF-8.
  const blob = new Blob(["\uFEFF" + buildCsv(data)], {
    type: "text/csv;charset=utf-8;",
  });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = "sales-dashboard.csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function useDashboard() {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    fetch("/api/dashboard")
      .then((res) => res.json())
      .then(setData)
      .catch((err) => setError(String(err)));
  }, []);

  return { data, error };
}

function Card({ title, subtitle, wide, children }) {
  return (
    <section className={"card" + (wide ? " wide" : "")}>
      <header>
        <h2>{title}</h2>
        {subtitle && <p>{subtitle}</p>}
      </header>
      {children}
    </section>
  );
}

function Kpis({ summary }) {
  const items = [
    ["Total revenue", money(summary.revenue)],
    ["Orders", summary.orders.toLocaleString("en-US")],
    ["Customers", summary.customers.toLocaleString("en-US")],
    ["Avg. order value", "$" + summary.avgOrder.toFixed(2)],
  ];
  return (
    <div className="kpis">
      {items.map(([label, value]) => (
        <div className="kpi" key={label}>
          <span>{label}</span>
          <strong>{value}</strong>
        </div>
      ))}
    </div>
  );
}

function MonthlySales({ data }) {
  const max = Math.max(...data.map((d) => d.revenue));
  return (
    <div className="bars">
      {data.map((d) => (
        <div className="col" key={d.month} title={`${d.month}: ${money(d.revenue)}`}>
          <div className="track">
            <div className="fill" style={{ height: (d.revenue / max) * 100 + "%" }} />
          </div>
          <span>{d.month}</span>
        </div>
      ))}
    </div>
  );
}

function RankList({ rows }) {
  const max = Math.max(...rows.map((r) => r.value));
  return (
    <ul className="rank">
      {rows.map((r) => (
        <li key={r.label}>
          <div className="rank-top">
            <span>{r.label}</span>
            <strong>{r.display}</strong>
          </div>
          <div className="track h">
            <div className="fill h" style={{ width: (r.value / max) * 100 + "%" }} />
          </div>
        </li>
      ))}
    </ul>
  );
}

function App() {
  const { data, error } = useDashboard();

  if (error) return <div className="state">Failed to load data: {error}</div>;
  if (!data) return <div className="state">Loading dashboard…</div>;

  const { summary, monthlySales, topProducts, demographics } = data;
  const totalGender = demographics.gender.reduce((sum, g) => sum + g.value, 0);

  return (
    <div className="page">
      <header>
        <div>
          <h1>Sales Dashboard</h1>
          <p>Monthly sales, top products and customer demographics</p>
        </div>
        <button className="btn" onClick={() => downloadCsv(data)}>
          Export CSV
        </button>
      </header>

      <Kpis summary={summary} />

      <div className="grid">
        <Card
          title="Monthly sales"
          subtitle="Revenue by month"
          wide
        >
          <MonthlySales data={monthlySales} />
        </Card>

        <Card title="Top products" subtitle="By revenue">
          <RankList
            rows={topProducts.map((p) => ({
              label: p.name,
              value: p.revenue,
              display: money(p.revenue),
            }))}
          />
        </Card>

        <Card title="Customers by age" subtitle="Number of customers">
          <RankList
            rows={demographics.age.map((a) => ({
              label: a.group,
              value: a.customers,
              display: a.customers.toLocaleString("en-US"),
            }))}
          />
        </Card>

        <Card title="Customers by gender" subtitle="Share of total customers" wide>
          <RankList
            rows={demographics.gender.map((g) => ({
              label: g.label,
              value: g.value,
              display: Math.round((g.value / totalGender) * 100) + "%",
            }))}
          />
        </Card>
      </div>
    </div>
  );
}

ReactDOM.createRoot(document.getElementById("root")).render(<App />);
