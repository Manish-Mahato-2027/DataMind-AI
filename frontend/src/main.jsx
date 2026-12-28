import { lazy, Suspense, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import axios from "axios";
import plotlyScript from "plotly.js/plotly-basic.min.js?url";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { flexRender, getCoreRowModel, useReactTable } from "@tanstack/react-table";
import {
  BarChart3,
  Database,
  FileText,
  LayoutDashboard,
  Lightbulb,
  Maximize2,
  Minimize2,
  Minus,
  Settings,
  Sparkles,
  Table2,
  TrendingUp,
} from "lucide-react";
import "./index.css";

axios.defaults.baseURL = import.meta.env.VITE_API_BASE_URL || "";
axios.interceptors.request.use((config) => {
  const token = localStorage.getItem("datamind_access_token");
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

const problem = (e) => {
  const detail = e.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) return detail.map((issue) => issue?.msg || String(issue)).join("; ");
  return "Cannot reach the server. Is the backend running?";
};
let plotlyScriptPromise;
const Plot = lazy(async () => {
  if (!window.Plotly) {
    plotlyScriptPromise ||= new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = plotlyScript;
      script.onload = resolve;
      script.onerror = () => reject(new Error("Could not load the Plotly chart library."));
      document.head.append(script);
    });
    await plotlyScriptPromise;
  }
  const factory = await import("react-plotly.js/factory");
  return { default: factory.default(window.Plotly) };
});
const chartPalette = ["#326bff", "#8247f5", "#23b7c8", "#f49a27", "#40b981", "#f06b8c"];
const navigation = [
  ["overview", "Overview", LayoutDashboard],
  ["datasets", "Datasets", Database],
  ["analyst", "AI Analyst", Sparkles],
  ["visualizations", "Visualizations", BarChart3],
  ["predictions", "Predictions", TrendingUp],
  ["reports", "Reports", FileText],
  ["settings", "Settings", Settings],
];

function AuthScreen({ onAuthenticated }) {
  const [mode, setMode] = useState("login");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const path = mode === "register" ? "/api/auth/register" : "/api/auth/login";
      const body = mode === "register" ? { name, email, password } : { email, password };
      const result = (await axios.post(path, body)).data;
      localStorage.setItem("datamind_access_token", result.access_token);
      onAuthenticated(result);
    } catch (requestError) {
      setError(problem(requestError));
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth-screen">
      <form className="auth-card" onSubmit={submit}>
        <span className="brand-mark auth-brand-mark" aria-hidden="true"><i /><i /><i /></span>
        <span className="panel-kicker">DATAMIND AI WORKSPACE</span>
        <h1>{mode === "register" ? "Create your account" : "Welcome back"}</h1>
        <p>Sign in to securely access your private datasets and analysis.</p>
        {error && <p role="alert" className="notice-error auth-error">{error}</p>}
        {mode === "register" && <label>Your name<input autoComplete="name" value={name} onChange={(event) => setName(event.target.value)} minLength={1} maxLength={120} required /></label>}
        <label>Email<input type="email" autoComplete="email" value={email} onChange={(event) => setEmail(event.target.value)} required /></label>
        <label>Password<input type="password" autoComplete={mode === "register" ? "new-password" : "current-password"} value={password} onChange={(event) => setPassword(event.target.value)} minLength={mode === "register" ? 10 : 1} maxLength={128} required /></label>
        {mode === "register" && <small className="auth-password-hint">Use at least 10 characters.</small>}
        <button className="button-primary" disabled={busy}>{busy ? "Please wait…" : mode === "register" ? "Create account" : "Sign in"}</button>
        <button className="auth-mode-toggle" type="button" onClick={() => { setMode(mode === "register" ? "login" : "register"); setError(""); }}>
          {mode === "register" ? "Already have an account? Sign in" : "New here? Create an account"}
        </button>
      </form>
    </main>
  );
}

function findDateColumns(data) {
  if (!data) return [];
  return data.columns.filter((column) => {
    if (/date|time/i.test(column.type)) return true;
    if (/int|float|double|decimal/i.test(column.type)) return false;
    const values = data.preview.map((row) => row[column.name]).filter((value) => value != null && value !== "");
    if (values.length < 3) return false;
    const parsed = values.filter((value) => typeof value === "string" && /\d/.test(value) && Number.isFinite(Date.parse(value)));
    return parsed.length >= Math.ceil(values.length * 0.8);
  });
}

function formatCurrency(value) {
  const amount = Number(value || 0);
  if (Math.abs(amount) >= 10_000_000) return `₹${(amount / 10_000_000).toFixed(3)} Cr`;
  if (Math.abs(amount) >= 100_000) return `₹${(amount / 100_000).toFixed(2)} L`;
  return new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(amount);
}

function formatColumnLabel(value) {
  return value.replace(/[_-]+/g, " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function Table({ rows }) {
  const keys = Object.keys(rows[0] || {});
  const table = useReactTable({
    data: rows,
    columns: keys.map((key) => ({
      accessorKey: key,
      header: formatColumnLabel(key),
      cell: (info) => {
        const value = info.getValue();
        return value == null ? "" : typeof value === "object" ? JSON.stringify(value) : String(value);
      },
    })),
    getCoreRowModel: getCoreRowModel(),
  });
  if (!rows.length) return <p className="empty-note">No rows to display.</p>;
  return (
    <div className="table-scroll">
      <table className="data-table">
        <thead>{table.getHeaderGroups().map((group) => (
          <tr key={group.id}><th scope="col">#</th>{group.headers.map((header) => (
            <th key={header.id} scope="col">{flexRender(header.column.columnDef.header, header.getContext())}</th>
          ))}</tr>
        ))}</thead>
        <tbody>{table.getRowModel().rows.map((row, index) => (
          <tr key={row.id}><th scope="row">{index + 1}</th>{row.getVisibleCells().map((cell) => (
            <td key={cell.id}>{flexRender(cell.column.columnDef.cell, cell.getContext())}</td>
          ))}</tr>
        ))}</tbody>
      </table>
    </div>
  );
}

function AnalysisChart({ chart }) {
  if (!chart || chart.type === "none" || !chart.x?.length || !chart.y?.length) return null;
  const pie = chart.type === "pie";
  const line = chart.type === "line";
  const scatter = chart.type === "scatter";
  const data = pie
    ? [{ type: "pie", labels: chart.x, values: chart.y, hole: 0.38, textinfo: "label+percent", marker: { colors: chartPalette } }]
    : [{
      type: line || scatter ? "scatter" : "bar",
      x: chart.x,
      y: chart.y,
      mode: line ? "lines+markers" : scatter ? "markers" : undefined,
      marker: { color: "#5b50d7", size: scatter ? 8 : undefined, opacity: scatter ? 0.75 : 1 },
      line: line ? { color: "#5b50d7", width: 3 } : undefined,
      hovertemplate: `%{x}<br>${chart.y_label || "Value"}: %{y:,.2f}<extra></extra>`,
    }];
  return (
    <div className="analysis-chart" role="img" aria-label={`${chart.type} chart of ${chart.y_label || "results"}`}>
      <Suspense fallback={<p className="empty-note">Loading interactive chart…</p>}>
        <Plot
          data={data}
          layout={{
            autosize: true,
            height: 245,
            margin: pie ? { t: 12, r: 12, b: 12, l: 12 } : { t: 16, r: 12, b: 55, l: 52 },
            paper_bgcolor: "transparent",
            plot_bgcolor: "transparent",
            font: { family: "Inter, system-ui, sans-serif", size: 10, color: "#647087" },
            showlegend: pie,
            xaxis: pie ? undefined : { title: chart.x_label, tickangle: chart.x.length > 8 ? -35 : 0, automargin: true, gridcolor: "#edf0f5" },
            yaxis: pie ? undefined : { title: chart.y_label, automargin: true, gridcolor: "#edf0f5", rangemode: "tozero" },
            ...(pie ? {} : { bargap: 0.35 }),
          }}
          config={{ displayModeBar: false, responsive: true, scrollZoom: false }}
          useResizeHandler
          style={{ width: "100%", height: "245px" }}
        />
      </Suspense>
    </div>
  );
}

function AnalysisMetrics({ summary }) {
  if (!summary) return null;
  const hasPrice = summary.average_price != null;
  const metrics = Object.entries(summary)
    .filter(([, value]) => typeof value === "number" && Number.isFinite(value))
    .map(([key, value]) => ({
      key,
      label: key === "total_rows"
        ? hasPrice ? "Total properties" : "Total records"
        : key.replace(/^(average|maximum|minimum)_/, (match) => `${match[0].toUpperCase()}${match.slice(1)} `).replace(/_/g, " "),
      value: key.includes("price")
        ? formatCurrency(value)
        : new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2 }).format(value),
    }))
    .slice(0, 4);
  if (!metrics.length) return null;
  return (
    <div className="analysis-metric-grid" aria-label="Analysis summary">
      {metrics.map((metric, index) => (
        <article className={`analysis-metric-card analysis-metric-${index}`} key={metric.key}>
          <span>{metric.label}</span><strong>{metric.value}</strong>
        </article>
      ))}
    </div>
  );
}

function ChartImage({ rows, xColumn, yColumn, height = 260, currency = false, type = "bar", onReady }) {
  const [imageUrl, setImageUrl] = useState(null);
  const [renderError, setRenderError] = useState("");
  const request = JSON.stringify({
    rows,
    x_column: xColumn,
    y_column: yColumn,
    chart_type: type,
    currency,
  });

  useEffect(() => {
    let active = true;
    let objectUrl;
    const controller = new AbortController();
    setImageUrl(null);
    setRenderError("");
    onReady?.(null);
    axios.post("/api/charts", JSON.parse(request), {
      responseType: "blob",
      signal: controller.signal,
    }).then((response) => {
      if (!active) return;
      objectUrl = URL.createObjectURL(response.data);
      setImageUrl(objectUrl);
      onReady?.(objectUrl);
    }).catch((e) => {
      if (active && !axios.isCancel(e)) {
        setRenderError(e.response?.status ? `Chart rendering failed (${e.response.status}).` : "Cannot reach the chart service.");
      }
    });
    return () => {
      active = false;
      controller.abort();
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [request, onReady]);

  return (
    <div className="chart-image-wrap" style={{ minHeight: height }}>
      {imageUrl
        ? <img className="chart-image" src={imageUrl} alt={`${type} chart: ${xColumn} by ${yColumn}`} style={{ maxHeight: height }} />
        : renderError
          ? <p role="alert" className="empty-note">{renderError}</p>
          : <p role="status" className="empty-note">Rendering chart…</p>}
    </div>
  );
}

function Chart({ rows, height = 260, currency = false, type = "bar", onReady }) {
  const keys = Object.keys(rows[0] || {});
  const y = keys.find((k) => typeof rows[0][k] === "number");
  const x = keys.find((k) => k !== y);
  if (!x || !y || rows.length < 2) return <p className="empty-note">Add a category and numeric field to see a chart.</p>;
  return <ChartImage rows={rows} xColumn={x} yColumn={y} height={height} currency={currency} type={type} onReady={onReady} />;
}

function DistributionChart({ rows, currency = false }) {
  const keys = Object.keys(rows[0] || {});
  const valueKey = keys.find((key) => typeof rows[0][key] === "number");
  const labelKey = keys.find((key) => key !== valueKey);
  const values = valueKey && rows.map((row) => row[valueKey]);
  if (!labelKey || !valueKey || rows.length < 2 || values.some((value) => value < 0) || values.every((value) => value === 0)) {
    return <p className="empty-note">A non-negative numeric field and category are needed for a distribution chart.</p>;
  }
  const total = values.reduce((sum, value) => sum + value, 0);
  return <div className="distribution-content"><ChartImage rows={rows} xColumn={labelKey} yColumn={valueKey} height={250} currency={currency} type="pie" />
    <ul className="distribution-legend">{rows.map((row, index) => (
      <li key={`${row[labelKey]}-${index}`}>
        <i style={{ backgroundColor: chartPalette[index % chartPalette.length] }} />
        <span>{row[labelKey]}</span>
        <small>{currency ? formatCurrency(row[valueKey]) : Number(row[valueKey]).toLocaleString("en-IN")} ({((row[valueKey] / total) * 100).toFixed(1)}%)</small>
      </li>
    ))}</ul>
  </div>;
}

function VisualizationExplanation({
  rows, categoryColumn, metricLabel, chartType, recommendationReason, currency, loading,
}) {
  const valueKey = Object.keys(rows[0] || {}).find((key) => typeof rows[0][key] === "number");
  const categoryKey = Object.keys(rows[0] || {}).find((key) => key !== valueKey);
  const ranked = valueKey && rows.length
    ? rows.filter((row) => Number.isFinite(row[valueKey])).slice().sort((left, right) => right[valueKey] - left[valueKey])
    : [];
  const highest = ranked[0];
  const lowest = ranked[ranked.length - 1];
  const displayValue = (value) => currency
    ? formatCurrency(value)
    : Number(value).toLocaleString("en-IN", { maximumFractionDigits: 2 });

  return (
    <aside className="visual-explainer" aria-label="Chart explanation">
      <header className="visual-explainer-heading">
        <span className="visual-explainer-avatar"><Sparkles aria-hidden="true" size={17} /></span>
        <span><strong>Chart explanation</strong><small>DataMind Analyst · selected data</small></span>
        <span className="visual-explainer-live"><i /> DATA-BASED</span>
      </header>
      <div className="visual-explainer-thread">
        {loading ? (
          <p role="status" className="empty-note">Reading the selected fields…</p>
        ) : !rows.length || !highest ? (
          <div className="visual-explainer-message"><span className="visual-explainer-avatar small">✦</span><p>Choose a category and metric with available values to see a chart explanation.</p></div>
        ) : (
          <>
            <div className="visual-explainer-message">
              <span className="visual-explainer-avatar small">✦</span>
              <p>This <strong>{formatColumnLabel(chartType)}</strong> chart compares <strong>{metricLabel}</strong> across <strong>{formatColumnLabel(categoryColumn)}</strong> groups. It summarizes the selected data; it does not establish cause and effect.</p>
            </div>
            <div className="visual-explainer-highlights">
              <article className="visual-highlight high">
                <span>Highest {formatColumnLabel(metricLabel)}</span>
                <strong>{highest[categoryKey]}</strong>
                <small>{displayValue(highest[valueKey])}</small>
              </article>
              {lowest && lowest !== highest && <article className="visual-highlight low">
                <span>Lowest {formatColumnLabel(metricLabel)}</span>
                <strong>{lowest[categoryKey]}</strong>
                <small>{displayValue(lowest[valueKey])}</small>
              </article>}
            </div>
            {chartType === "line" ? (
              <div className="visual-line-key">
                <i style={{ backgroundColor: chartPalette[0] }} />
                <p>The line color represents <strong>{metricLabel}</strong> across {formatColumnLabel(categoryColumn)}.</p>
              </div>
            ) : (
              <section className="visual-color-key">
                <header><strong>WHAT THE COLORS REPRESENT</strong><small>{formatColumnLabel(categoryColumn)}</small></header>
                <ul>{rows.slice(0, 12).map((row, index) => (
                  <li key={`${row[categoryKey]}-${index}`}>
                    <i style={{ backgroundColor: chartPalette[index % chartPalette.length] }} />
                    <span>{row[categoryKey]}</span>
                    <strong>{displayValue(row[valueKey])}</strong>
                  </li>
                ))}</ul>
                {rows.length > 12 && <small className="visual-color-more">Showing 12 of {rows.length.toLocaleString("en-IN")} groups.</small>}
              </section>
            )}
            {recommendationReason && <div className="visual-explainer-recommendation"><span>WHY THIS CHART</span><p>{recommendationReason}</p></div>}
          </>
        )}
      </div>
    </aside>
  );
}

function VisualizationPanel({ dataset, busy }) {
  const [categoryColumn, setCategoryColumn] = useState("");
  const [metric, setMetric] = useState("");
  const [chartType, setChartType] = useState("recommended");
  const [visualization, setVisualization] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [chartImageUrl, setChartImageUrl] = useState(null);

  useEffect(() => {
    setCategoryColumn("");
    setMetric("");
    setChartType("recommended");
    setVisualization(null);
    setChartImageUrl(null);
  }, [dataset?.dataset_id]);

  useEffect(() => {
    if (!dataset?.dataset_id) return undefined;
    let active = true;
    const controller = new AbortController();
    setLoading(true);
    setError("");
    setVisualization(null);
    setChartImageUrl(null);
    axios.post(`/api/datasets/${dataset.dataset_id}/visualization`, {
      category_column: categoryColumn || null,
      metric: metric || null,
    }, { signal: controller.signal }).then(({ data: result }) => {
      if (!active) return;
      setVisualization(result);
      setCategoryColumn((current) => current || result.category_column || "");
      setMetric((current) => current || result.metric || "");
    }).catch((e) => {
      if (active && !axios.isCancel(e)) setError(problem(e));
    }).finally(() => {
      if (active) setLoading(false);
    });
    return () => {
      active = false;
      controller.abort();
    };
  }, [dataset?.dataset_id, dataset?.version, categoryColumn, metric]);

  const rows = visualization?.rows || [];
  const selectedType = chartType === "recommended"
    || (chartType === "line" && !visualization?.is_temporal)
    || (chartType === "pie" && !visualization?.pie_eligible)
    ? visualization?.recommendation || "bar"
    : chartType;
  const categoryOptions = visualization?.category_columns || [];
  const metricOptions = visualization?.metrics || [];
  const categoryLabel = formatColumnLabel(categoryColumn);
  const metricLabel = visualization?.metric_label || "metric";

  return (
    <section className="panel screen-panel">
      <div className="visual-controls">
        <label>Category field
          <select value={categoryColumn} onChange={(event) => {
            setCategoryColumn(event.target.value);
            setChartType("recommended");
          }} disabled={loading && !visualization}>
            {categoryOptions.length
              ? categoryOptions.map((option) => <option key={option.name} value={option.name}>{formatColumnLabel(option.name)}</option>)
              : <option value="">No suitable category found</option>}
          </select>
        </label>
        <label>Numeric metric
          <select value={metric} onChange={(event) => setMetric(event.target.value)} disabled={!metricOptions.length}>
            {metricOptions.map((option) => <option key={option.value} value={option.value}>{formatColumnLabel(option.label)}</option>)}
          </select>
        </label>
        <label>Chart type
          <select value={chartType} onChange={(event) => setChartType(event.target.value)}>
            <option value="recommended">Recommended ({visualization?.recommendation || "loading"})</option>
            <option value="bar">Bar chart</option>
            <option value="line" disabled={!visualization?.is_temporal}>Line chart (date fields)</option>
            <option value="pie" disabled={!visualization?.pie_eligible}>Pie chart (small non-negative groups)</option>
          </select>
        </label>
        <a className="button-secondary" href={chartImageUrl || undefined} download="datamind-visualization.png" aria-disabled={!chartImageUrl || busy || loading} onClick={(event) => { if (!chartImageUrl || busy || loading) event.preventDefault(); }}>Download PNG</a>
      </div>
      <div className="visualization-layout">
        <div className="visualization-canvas">
          <div className="panel-heading"><div><span className="panel-kicker">DATA-BASED RECOMMENDATION</span><h2>{categoryColumn && rows.length ? `${categoryLabel} by ${metricLabel}` : "Dataset chart"}</h2></div></div>
          {error
            ? <p role="alert" className="empty-note">{error}</p>
            : loading && !visualization
              ? <p role="status" className="empty-note">Analyzing available fields…</p>
              : !rows.length
                ? <p className="empty-note">Upload data with a category field that has at least two distinct values to create a chart.</p>
                : <>
                  <p className="chart-recommendation"><strong>Recommended: {formatColumnLabel(visualization.recommendation)} chart.</strong> {visualization.recommendation_reason}</p>
                  <Chart rows={rows} height={440} currency={metric === "__revenue__"} type={selectedType} onReady={setChartImageUrl} />
                </>}
        </div>
        <VisualizationExplanation
          rows={rows}
          categoryColumn={categoryColumn}
          metricLabel={metricLabel}
          chartType={selectedType}
          recommendationReason={visualization?.recommendation_reason}
          currency={metric === "__revenue__"}
          loading={loading && !visualization}
        />
      </div>
      <p className="screen-footnote">The recommendation uses your selected field’s type and category distribution. You can override it with any chart type that fits the data.</p>
    </section>
  );
}

function WorkspacePage({
  activeSection, data, upload, busy, numericColumns, dateColumns, completeness,
  forecastDate, setForecastDate,
  forecastTarget, setForecastTarget, horizon, setHorizon, forecast, forecastResult,
  findAnomalies, anomalyResult, onNavigate, datasets, selectDataset, cleaningMode,
  setCleaningMode, removeDuplicates, setRemoveDuplicates, fillValue, setFillValue,
  applyCleaning, versions, user, logout, reports, reportType, setReportType,
  createReport, downloadReport,
}) {
  const heading = {
    datasets: ["Datasets", "Manage the dataset loaded in this local workspace."],
    preview: ["Dataset preview", "Review the uploaded data and data-quality profile."],
    visualizations: ["Visualizations", "Choose data fields and get a chart recommendation."],
    predictions: ["Predictions", "Forecast a numeric time series or review unusual records."],
    reports: ["Reports", "Generate and download a report from your private datasets."],
    settings: ["Settings", "Manage your account and private workspace."],
  }[activeSection] || ["Workspace", "Explore your data."];

  return (
    <>
      <section className="page-heading">
        <div><h1>{heading[0]}</h1><p>{heading[1]}</p></div>
      </section>

      {activeSection === "datasets" && (
        !data ? (
          <section className="panel workspace-empty">
            <span className="panel-symbol blue-symbol">▤</span>
            <h2>No dataset uploaded</h2>
            <p>Upload a CSV, Excel, or JSON file to inspect its fields, data quality, and preview.</p>
            <label className="button-primary upload-button">Choose a dataset<input type="file" accept=".csv,.xlsx,.json" disabled={busy} onChange={(e) => { upload(e.target.files[0]); e.target.value = ""; }} /></label>
          </section>
        ) : (
          <div className="screen-stack">
            <section className="panel screen-panel">
              <div className="panel-heading"><div><span className="panel-kicker">CURRENT DATASET</span><h2>{data.name}</h2></div><span className="status-pill">Available</span></div>
              <div className="dataset-summary-grid">
                <div><strong>{data.rows.toLocaleString()}</strong><span>Rows</span></div>
                <div><strong>{data.columns.length}</strong><span>Columns</span></div>
                <div><strong>{completeness.toFixed(1)}%</strong><span>Completeness</span></div>
                <div><strong>{data.duplicates.toLocaleString()}</strong><span>Duplicate rows</span></div>
              </div>
              <div className="column-list">{data.columns.map((column) => <span className="column-chip" key={column.name}><strong>{column.name}</strong><small>{column.type}</small></span>)}</div>
              <div className="screen-actions"><button className="button-secondary" onClick={() => onNavigate("preview")}>Open preview &amp; cleaning</button>
                <label className="button-primary upload-button">Replace dataset<input type="file" accept=".csv,.xlsx,.json" disabled={busy} onChange={(e) => { upload(e.target.files[0]); e.target.value = ""; }} /></label></div>
            </section>
            <section className="panel screen-panel">
              <div className="panel-heading"><div><span className="panel-kicker">YOUR WORKSPACE</span><h2>Saved datasets</h2></div><span className="subtle-count">{datasets.length} total</span></div>
              {datasets.length ? <div className="saved-dataset-list">{datasets.map((item) => <button key={item.dataset_id} className={item.dataset_id === data?.dataset_id ? "saved-dataset active" : "saved-dataset"} onClick={() => selectDataset(item.dataset_id)}><span><strong>{item.name}</strong><small>{item.rows.toLocaleString()} rows · version {item.version}</small></span><span>{item.dataset_id === data?.dataset_id ? "Current" : "Open"}</span></button>)}</div> : <p className="empty-note">Upload a dataset to add it to your private library.</p>}
            </section>
          </div>
        )
      )}

      {activeSection === "preview" && (
        !data ? <section className="panel workspace-empty"><h2>Upload a dataset first</h2><p>Dataset preview and quality suggestions appear after upload.</p></section> : (
          <div className="screen-stack">
            <section className="panel screen-panel">
              <div className="panel-heading"><div><span className="panel-kicker">DATASET</span><h2>{data.name}</h2></div><button className="button-secondary" onClick={() => onNavigate("datasets")}>Back to datasets</button></div>
              <div className="dataset-summary-grid">
                <div><strong>{data.rows.toLocaleString()}</strong><span>Total rows</span></div>
                <div><strong>{data.columns.length}</strong><span>Fields</span></div>
                <div><strong>{data.missing.toLocaleString()}</strong><span>Missing values</span></div>
                <div><strong>{data.duplicates.toLocaleString()}</strong><span>Duplicate rows</span></div>
              </div>
              <Table rows={data.preview} />
              <div className="column-list">{data.columns.map((column) => <span className="column-chip" key={column.name}><strong>{column.name}</strong><small>{column.type}</small></span>)}</div>
            </section>
            <section className="panel screen-panel">
              <div className="panel-heading"><div><span className="panel-kicker">QUALITY REVIEW</span><h2>Cleaning suggestions</h2></div><span className="status-pill status-neutral">Preview only</span></div>
              <ul className="quality-list">
                <li><span>{data.missing ? "Review" : "Clear"}</span><p>{data.missing ? `${data.missing.toLocaleString()} missing values were detected. Review the affected fields before deciding how to handle them.` : "No missing values were detected in the uploaded dataset."}</p></li>
                <li><span>{data.duplicates ? "Review" : "Clear"}</span><p>{data.duplicates ? `${data.duplicates.toLocaleString()} duplicate rows were detected and may need review.` : "No duplicate rows were detected."}</p></li>
              </ul>
              <div className="cleaning-controls">
                <label>Missing values<select value={cleaningMode} onChange={(event) => setCleaningMode(event.target.value)}><option value="keep">Keep unchanged</option><option value="drop_rows">Remove rows with missing values</option><option value="fill_mean_mode">Fill with mean / most common</option><option value="fill_value">Fill with a chosen value</option></select></label>
                {cleaningMode === "fill_value" && <label>Replacement value<input value={fillValue} maxLength={200} onChange={(event) => setFillValue(event.target.value)} /></label>}
                <label className="cleaning-checkbox"><input type="checkbox" checked={removeDuplicates} onChange={(event) => setRemoveDuplicates(event.target.checked)} /> Remove duplicate rows</label>
                <button className="button-primary" disabled={busy || (cleaningMode === "keep" && !removeDuplicates)} onClick={applyCleaning}>Apply and save as new version</button>
              </div>
              <p className="screen-footnote">The original upload is preserved. Approved changes create a new dataset version.</p>
            </section>
            {versions.length > 0 && <section className="panel screen-panel"><div className="panel-heading"><div><span className="panel-kicker">VERSION HISTORY</span><h2>Dataset versions</h2></div></div><ol className="version-list">{versions.map((version) => <li key={version.version}><strong>Version {version.version}</strong><span>{version.cleaning_log.length ? version.cleaning_log.map((item) => item.action).join(", ") : "Original upload"}</span></li>)}</ol></section>}
          </div>
        )
      )}

      {activeSection === "visualizations" && (
        !data ? <section className="panel workspace-empty"><h2>Upload a dataset to visualize it</h2><p>Charts use the dataset summary currently returned by the backend.</p></section> : (
          <div className="screen-stack">
            <VisualizationPanel dataset={data} busy={busy} />
          </div>
        )
      )}

      {activeSection === "predictions" && (
        !data ? <section className="panel workspace-empty"><h2>Upload a dataset to get started</h2><p>Forecasting and anomaly detection need numeric data, and forecasting also needs a date field.</p></section> : (
          <div className="advanced-grid prediction-screen">
            <article className="panel tool-panel">
              <div className="tool-title"><span className="tool-icon violet">↗</span><div><h3>Forecast</h3><span>Time-series baseline</span></div></div>
              <p className="panel-description">Fit a linear trend and evaluate it on a chronological holdout before forecasting.</p>
              {dateColumns.length ? <form onSubmit={forecast} className="tool-form">
                <label>Date column<select value={forecastDate} onChange={(e) => setForecastDate(e.target.value)} required>{dateColumns.map((column) => <option key={column.name} value={column.name}>{column.name}</option>)}</select></label>
                <label>Numeric target<select value={forecastTarget} onChange={(e) => setForecastTarget(e.target.value)} required><option value="" disabled>Select target</option>{numericColumns.map((column) => <option key={column.name} value={column.name}>{column.name}</option>)}</select></label>
                <label>Periods ahead<input type="number" min="1" max="90" value={horizon} onChange={(e) => setHorizon(e.target.value)} required /></label>
                <button className="button-secondary" disabled={busy || !forecastTarget}>Run forecast</button>
              </form> : <p className="tool-empty">No date field detected. Upload a dataset with dates to forecast.</p>}
              {forecastResult && <div className="tool-result"><p>Holdout MAE <strong>{forecastResult.mae.toFixed(2)}</strong> · RMSE <strong>{forecastResult.rmse.toFixed(2)}</strong></p><Chart rows={forecastResult.predictions} /><Table rows={forecastResult.predictions} /></div>}
            </article>
            <article className="panel tool-panel">
              <div className="tool-title"><span className="tool-icon amber">⌁</span><div><h3>Anomaly detection</h3><span>Isolation Forest</span></div></div>
              <p className="panel-description">Find unusual patterns in complete numeric rows. Review flagged records before acting on them.</p>
              <button className="button-secondary" onClick={findAnomalies} disabled={busy || numericColumns.length === 0 || data.rows < 20}>Find anomalies</button>
              {!numericColumns.length && <p className="tool-empty">No numeric fields are available in this dataset.</p>}
              {numericColumns.length > 0 && data.rows < 20 && <p className="tool-empty">At least 20 complete numeric rows are needed for anomaly detection.</p>}
              {anomalyResult && <div className="tool-result"><p>Flagged <strong>{anomalyResult.anomaly_count}</strong> of {anomalyResult.checked_rows} complete rows; excluded {anomalyResult.excluded_rows} incomplete rows.</p><Table rows={anomalyResult.anomalies.map((item) => ({ row_number: item.row_number, score: item.score, ...item.values }))} /></div>}
            </article>
          </div>
        )
      )}

      {activeSection === "reports" && <div className="screen-stack">
        <section className="panel screen-panel">
          <div className="panel-heading"><div><span className="panel-kicker">EXPORT</span><h2>Generate a dataset report</h2></div></div>
          {!data ? <p className="empty-note">Choose or upload a dataset before generating a report.</p> : <div className="report-controls"><p>Report for <strong>{data.name}</strong> · {data.rows.toLocaleString()} rows</p><label>Format<select value={reportType} onChange={(event) => setReportType(event.target.value)}><option value="pdf">PDF summary</option><option value="xlsx">Excel workbook</option><option value="csv">CSV data</option></select></label><button className="button-primary" disabled={busy} onClick={createReport}>Generate report</button></div>}
        </section>
        <section className="panel screen-panel">
          <div className="panel-heading"><div><span className="panel-kicker">SAVED REPORTS</span><h2>Report history</h2></div><span className="subtle-count">{reports.length} reports</span></div>
          {reports.length ? <div className="saved-dataset-list">{reports.map((report) => <div className="saved-dataset" key={report.report_id}><span><strong>{report.dataset_name || report.report_type.toUpperCase() + " report"}</strong><small>{report.report_type.toUpperCase()} · {new Date(report.created_at).toLocaleString()}</small></span><button className="button-secondary" onClick={() => downloadReport(report)}>Download</button></div>)}</div> : <p className="empty-note">No reports generated yet.</p>}
        </section>
      </div>}

      {activeSection === "settings" && (
        <section className="panel screen-panel settings-panel">
          <div className="panel-heading"><div><span className="panel-kicker">ACCOUNT</span><h2>{user?.name || "Your account"}</h2></div><span className="status-pill">Signed in</span></div>
          <dl className="settings-list"><div><dt>Email</dt><dd>{user?.email}</dd></div><div><dt>Data ownership</dt><dd>Only your account can access its datasets, chat history and reports.</dd></div><div><dt>Storage</dt><dd>Dataset files and metadata are stored by the backend and survive restarts.</dd></div></dl>
          <button className="button-secondary" onClick={logout}>Sign out</button>
        </section>
      )}
    </>
  );
}

function App() {
  const [authToken, setAuthToken] = useState(() => localStorage.getItem("datamind_access_token") || "");
  const [authLoading, setAuthLoading] = useState(true);
  const [user, setUser] = useState(null);
  const [data, setData] = useState(null);
  const [datasets, setDatasets] = useState([]);
  const [versions, setVersions] = useState([]);
  const [cleaningMode, setCleaningMode] = useState("keep");
  const [removeDuplicates, setRemoveDuplicates] = useState(false);
  const [fillValue, setFillValue] = useState("");
  const [reports, setReports] = useState([]);
  const [reportType, setReportType] = useState("pdf");
  const [datasetLoading, setDatasetLoading] = useState(true);
  const [backendStatus, setBackendStatus] = useState({ checking: true, connected: false, aiConfigured: false });
  const [chat, setChat] = useState([]);
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [activeSection, setActiveSection] = useState("overview");
  const [chatMinimized, setChatMinimized] = useState(false);
  const [chatMaximized, setChatMaximized] = useState(false);
  const [documentFile, setDocumentFile] = useState(null);
  const [ragQuestion, setRagQuestion] = useState("");
  const [ragResult, setRagResult] = useState(null);
  const [forecastDate, setForecastDate] = useState("");
  const [forecastTarget, setForecastTarget] = useState("");
  const [horizon, setHorizon] = useState(7);
  const [forecastResult, setForecastResult] = useState(null);
  const [anomalyResult, setAnomalyResult] = useState(null);

  useEffect(() => {
    if (!chatMaximized) return undefined;
    const closeOnEscape = (event) => {
      if (event.key === "Escape") setChatMaximized(false);
    };
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [chatMaximized]);

  useEffect(() => {
    let active = true;
    const checkBackend = async () => {
      try {
        const response = await axios.get("/api/health", { timeout: 3000 });
        if (active && response.data?.status === "ok") {
          setBackendStatus({ checking: false, connected: true, aiConfigured: Boolean(response.data.ai_configured) });
        } else if (active) {
          setBackendStatus({ checking: false, connected: false, aiConfigured: false });
        }
      } catch {
        if (active) setBackendStatus({ checking: false, connected: false, aiConfigured: false });
      }
    };
    checkBackend();
    const interval = window.setInterval(checkBackend, 15000);
    return () => {
      active = false;
      window.clearInterval(interval);
    };
  }, []);

  useEffect(() => {
    let active = true;
    if (!authToken) {
      setUser(null);
      setAuthLoading(false);
      return () => { active = false; };
    }
    setAuthLoading(true);
    axios.get("/api/auth/me", { timeout: 5000 }).then((response) => {
      if (active) setUser(response.data);
    }).catch(() => {
      if (!active) return;
      localStorage.removeItem("datamind_access_token");
      setAuthToken("");
      setUser(null);
    }).finally(() => {
      if (active) setAuthLoading(false);
    });
    return () => { active = false; };
  }, [authToken]);

  useEffect(() => {
    let active = true;
    if (!authToken) {
      setData(null);
      setDatasets([]);
      setVersions([]);
      setChat([]);
      setDatasetLoading(false);
      return () => { active = false; };
    }
    const restoreDataset = async () => {
      try {
        const [latestResponse, libraryResponse] = await Promise.all([
          axios.get("/api/datasets/latest", { timeout: 5000 }),
          axios.get("/api/datasets", { timeout: 5000 }),
        ]);
        const restored = latestResponse.data?.dataset;
        const library = libraryResponse.data?.datasets || [];
        if (active) setDatasets(library);
        if (active && restored) {
          setData(restored);
          const numeric = restored.columns.filter((column) => /int|float|double|decimal/i.test(column.type));
          setForecastTarget(numeric[0]?.name || "");
          const dates = findDateColumns(restored);
          setForecastDate(dates[0]?.name || "");
          const versionResponse = await axios.get(`/api/datasets/${restored.dataset_id}/versions`, { timeout: 5000 });
          if (active) setVersions(versionResponse.data.versions || []);
        } else if (active) {
          setData(null);
          setVersions([]);
        }
      } catch (e) {
        if (active && e.response?.status !== 401) setError(String(problem(e)));
      } finally {
        if (active) setDatasetLoading(false);
      }
    };
    setDatasetLoading(true);
    restoreDataset();
    return () => { active = false; };
  }, [authToken]);

  useEffect(() => {
    let active = true;
    if (!authToken || !data?.dataset_id) {
      setChat([]);
      return () => { active = false; };
    }
    axios.get("/api/history", { params: { dataset_id: data.dataset_id } }).then((response) => {
      if (!active) return;
      const session = response.data.sessions?.[0];
      const messages = session?.messages || [];
      const restored = [];
      for (let index = 0; index < messages.length - 1; index += 1) {
        const questionMessage = messages[index];
        const answerMessage = messages[index + 1];
        if (questionMessage.role === "user" && answerMessage.role === "assistant") {
          restored.push({
            question: questionMessage.content,
            answer: answerMessage.content,
            sql: answerMessage.sql,
            rows: answerMessage.rows,
            summary: answerMessage.summary,
            table: answerMessage.table,
            chart: answerMessage.chart,
            insights: answerMessage.insights,
          });
          index += 1;
        }
      }
      setChat(restored);
    }).catch((e) => {
      if (active) setError(String(problem(e)));
    });
    return () => { active = false; };
  }, [authToken, data?.dataset_id]);

  useEffect(() => {
    let active = true;
    if (!authToken || activeSection !== "reports") return () => { active = false; };
    axios.get("/api/reports").then((response) => {
      if (active) setReports(response.data.reports || []);
    }).catch((e) => {
      if (active) setError(String(problem(e)));
    });
    return () => { active = false; };
  }, [authToken, activeSection]);

  async function run(task) {
    setBusy(true); setError("");
    try { await task(); } catch (e) { setError(String(problem(e))); }
    setBusy(false);
  }
  const upload = (file) => file && run(async () => {
    const body = new FormData();
    body.append("file", file);
    const uploaded = (await axios.post("/api/datasets", body)).data;
    setData(uploaded);
    setDatasets((current) => [uploaded, ...current.filter((item) => item.dataset_id !== uploaded.dataset_id)]);
    setVersions([{ version: uploaded.version, cleaning_log: [] }]);
    setChat([]);
    setRagResult(null);
    setForecastResult(null);
    setAnomalyResult(null);
    const numeric = uploaded.columns.filter((column) => /int|float|double|decimal/i.test(column.type));
    setForecastTarget(numeric[0]?.name || "");
    const dates = findDateColumns(uploaded);
    setForecastDate(dates[0]?.name || "");
  });
  const ask = (e) => {
    e.preventDefault();
    run(async () => {
      const res = await axios.post("/api/chat", { dataset_id: data.dataset_id, question });
      setChat((c) => [...c, { question, ...res.data }]);
      setQuestion("");
    });
  };
  const uploadDocument = (e) => {
    e.preventDefault();
    if (!documentFile || !data) return;
    run(async () => {
      const body = new FormData();
      body.append("file", documentFile);
      await axios.post(`/api/documents/${data.dataset_id}`, body);
      setDocumentFile(null);
      e.target.reset();
    });
  };
  const askDocuments = (e) => {
    e.preventDefault();
    run(async () => {
      const response = await axios.post("/api/rag", {
        dataset_id: data.dataset_id,
        question: ragQuestion,
      });
      setRagResult(response.data);
      setRagQuestion("");
    });
  };
  const forecast = (e) => {
    e.preventDefault();
    run(async () => {
      const response = await axios.post("/api/predictions", {
        dataset_id: data.dataset_id,
        date_column: forecastDate,
        target_column: forecastTarget,
        horizon: Number(horizon),
      });
      setForecastResult(response.data);
    });
  };
  const findAnomalies = () => run(async () => {
    const response = await axios.post("/api/anomalies", { dataset_id: data.dataset_id });
    setAnomalyResult(response.data);
  });
  const logout = () => {
    localStorage.removeItem("datamind_access_token");
    setAuthToken("");
    setData(null);
    setDatasets([]);
    setVersions([]);
    setReports([]);
    setChat([]);
    setError("");
  };
  const selectDataset = (datasetId) => run(async () => {
    const selected = datasets.find((item) => item.dataset_id === datasetId);
    if (!selected) return;
    setData(selected);
    setForecastResult(null);
    setAnomalyResult(null);
    const response = await axios.get(`/api/datasets/${datasetId}/versions`);
    setVersions(response.data.versions || []);
  });
  const applyCleaning = () => run(async () => {
    const response = await axios.post(`/api/datasets/${data.dataset_id}/clean`, {
      missing_values: cleaningMode,
      remove_duplicates: removeDuplicates,
      fill_value: fillValue,
    });
    const updated = response.data.dataset;
    setData(updated);
    setDatasets((current) => current.map((item) => item.dataset_id === updated.dataset_id ? updated : item));
    setChat([]);
    const history = await axios.get(`/api/datasets/${updated.dataset_id}/versions`);
    setVersions(history.data.versions || []);
    setCleaningMode("keep");
    setRemoveDuplicates(false);
  });
  const createReport = () => run(async () => {
    const response = await axios.post("/api/reports", {
      dataset_id: data.dataset_id,
      report_type: reportType,
    });
    setReports((current) => [{ ...response.data, dataset_name: data.name }, ...current]);
  });
  const downloadReport = (report) => run(async () => {
    const response = await axios.get(report.download_url, { responseType: "blob" });
    const objectUrl = URL.createObjectURL(response.data);
    const link = document.createElement("a");
    link.href = objectUrl;
    link.download = `datamind-report.${report.report_type}`;
    document.body.append(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
  });
  const onAuthenticated = (result) => {
    setUser(result.user);
    setAuthToken(result.access_token);
    setAuthLoading(false);
  };
  const numericColumns = data?.columns.filter((column) => /int|float|double|decimal/i.test(column.type)) || [];
  const dateColumns = findDateColumns(data);
  const completeness = data?.rows && data.columns.length
    ? Math.max(0, 100 - (data.missing / (data.rows * data.columns.length)) * 100)
    : 0;
  const overview = data?.overview;
  const categoryColumn = data?.columns.find((column) => column.name === overview?.category_column)
    || data?.columns.find((column) => !numericColumns.some((numeric) => numeric.name === column.name));
  const groups = overview?.categories || [];
  const revenue = overview?.revenue;
  const units = overview?.units;
  const chartValueKey = revenue ? "revenue" : numericColumns[0]?.name;
  const chartRows = categoryColumn && chartValueKey && groups.length
    ? groups.map((group) => ({
      [categoryColumn.name]: group.label,
      [chartValueKey]: revenue ? group.revenue : group.sums[chartValueKey],
    })).filter((row) => Number.isFinite(row[chartValueKey]))
    : data?.preview || [];
  const topGroup = groups[0];
  const navigate = (event, id) => {
    event.preventDefault();
    setActiveSection(id);
    window.scrollTo({ top: 0, behavior: "smooth" });
  };
  const navigateFromScreen = (id) => {
    setActiveSection(id);
    window.scrollTo({ top: 0, behavior: "smooth" });
  };
  if (authLoading) return <main className="auth-screen" role="status"><span className="loader" /> Loading your private workspace…</main>;
  if (!authToken || !user) return <AuthScreen onAuthenticated={onAuthenticated} />;
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a className="brand" href="#overview" aria-label="DataMind AI home" onClick={(event) => navigate(event, "overview")}>
          <span className="brand-mark" aria-hidden="true"><i /><i /><i /></span>
          <span><strong>DataMind AI</strong><small>Autonomous Data Analyst</small></span>
        </a>
        <nav className="side-nav" aria-label="Main navigation">
          {navigation.map(([id, label, Icon]) => (
            <a key={id} href={`#${id}`} onClick={(event) => navigate(event, id)} aria-current={activeSection === id || (id === "datasets" && activeSection === "preview") ? "page" : undefined} className={activeSection === id || (id === "datasets" && activeSection === "preview") ? "nav-link active" : "nav-link"}>
              <span className="nav-mark" aria-hidden="true"><Icon size={18} strokeWidth={1.8} /></span>{label}
            </a>
          ))}
        </nav>
        <div className="sidebar-note">
          <img src="/analyst-illustration.svg" alt="" aria-hidden="true" />
          <strong>Ask. Analyze. Predict.</strong>
          <span>Turn your data into actionable insights with AI.</span>
        </div>
        <div className="workspace-user">
          <span className="user-avatar">{user.name.slice(0, 1).toUpperCase()}</span>
          <span><strong>{user.name}</strong><small>Private account</small></span>
        </div>
      </aside>

      <div className="app-main">
        <header className="topbar">
          <div className="topbar-copy"><span className="eyebrow">DATAMIND AI / WORKSPACE</span><strong>{navigation.find(([id]) => id === activeSection)?.[1] || "Dataset preview"}</strong></div>
          <div className="topbar-actions">
            <span className={`connection-state ${backendStatus.connected ? "status-connected" : backendStatus.checking ? "status-checking" : "status-offline"}`} aria-live="polite">
              <i />{backendStatus.checking ? "Checking backend" : backendStatus.connected ? "Backend connected" : "Backend offline"}
            </span>
            {backendStatus.connected && !backendStatus.aiConfigured && <span className="backend-hint" title="Set GROQ_API_KEY in backend/.env to enable AI chat and document answers">AI key not configured</span>}
            <label className="button-primary upload-button">
              <span aria-hidden="true">＋</span> Upload data
              <input type="file" accept=".csv,.xlsx,.json" disabled={busy} onChange={(e) => { upload(e.target.files[0]); e.target.value = ""; }} />
            </label>
          </div>
        </header>
        <nav className="mobile-nav" aria-label="Main navigation">
          {navigation.map(([id, label]) => <a key={id} href={`#${id}`} onClick={(event) => navigate(event, id)} aria-current={activeSection === id || (id === "datasets" && activeSection === "preview") ? "page" : undefined}>{label}</a>)}
        </nav>

        {error && <p role="alert" className="notice notice-error">{error}</p>}
        {busy && <p role="status" className="notice notice-loading"><span className="loader" /> Working on your request…</p>}

        <div className={`workspace-grid ${activeSection === "overview" ? "" : activeSection === "analyst" ? "workspace-grid-analyst" : "workspace-grid-single"}`}>
          <main className="dashboard">
            {activeSection === "overview" ? (
            <>
            <section id="overview" className="page-heading">
              <div><h1>Overview</h1><p>A quick snapshot of your data, insights, and AI analysis.</p></div>
            </section>

            {data && (
              <section className="dataset-toolbar" aria-label="Current dataset">
                <strong>Dataset</strong>
                <span className="dataset-selector"><span className="file-mark">▤</span><span>{data.name}</span><span className="selector-chevron">⌄</span></span>
                <span className="dataset-stats">Rows: <strong>{data.rows.toLocaleString()}</strong><i /> Columns: <strong>{data.columns.length}</strong></span>
                <label className="button-primary upload-button">
                  ＋ Upload Data (CSV, Excel, JSON)
                  <input type="file" accept=".csv,.xlsx,.json" disabled={busy} onChange={(e) => { upload(e.target.files[0]); e.target.value = ""; }} />
                </label>
              </section>
            )}

            {!data && datasetLoading ? (
              <section className="welcome-card" role="status"><span className="loader" /> Loading the latest dataset…</section>
            ) : !data ? (
              <section id="datasets" className="welcome-card">
                <img className="welcome-illustration" src="/analyst-illustration.svg" alt="" aria-hidden="true" />
                <span className="panel-kicker">YOUR DATA WORKSPACE</span>
                <h2>Start with a dataset</h2>
                <p>Upload a CSV, Excel, or JSON file to preview your data, explore visualizations, and ask the AI Analyst questions.</p>
                <label className="button-primary upload-button">
                  Choose a file
                  <input type="file" accept=".csv,.xlsx,.json" disabled={busy} onChange={(e) => { upload(e.target.files[0]); e.target.value = ""; }} />
                </label>
                <span className="supported-files">CSV · XLSX · JSON <span>•</span> Up to 10 MB</span>
              </section>
            ) : (
              <>
                <section className="metric-grid" aria-label="Dataset summary">
                  <article className="metric-card metric-blue"><span className="metric-icon">₹</span><span className="metric-label">{revenue ? "Total Revenue" : "Total rows"}</span><strong>{revenue ? formatCurrency(revenue.total) : data.rows.toLocaleString()}</strong><small>{revenue?.derived ? "Estimated from quantity × price" : revenue ? `Sum of ${revenue.label}` : "Records in this dataset"}</small></article>
                  <article className="metric-card metric-green"><span className="metric-icon">▣</span><span className="metric-label">{units ? "Units Sold" : "Numeric fields"}</span><strong>{units ? Number(units.total).toLocaleString("en-IN") : numericColumns.length}</strong><small>{units ? `Total ${units.label.replace(/_/g, " ")}` : "Available for analysis"}</small></article>
                  <article className="metric-card metric-violet"><span className="metric-icon">🏆</span><span className="metric-label">{categoryColumn ? `Top ${formatColumnLabel(categoryColumn.name)}` : "Columns"}</span><strong>{revenue?.top_category || topGroup?.label || data.columns.length}</strong><small>{revenue?.top_category_total != null ? `${formatCurrency(revenue.top_category_total)} revenue` : topGroup ? `${topGroup.count.toLocaleString()} records` : "Fields in this dataset"}</small></article>
                  <article className="metric-card metric-amber"><span className="metric-icon">◉</span><span className="metric-label">Data quality</span><strong>{completeness.toFixed(1)}%</strong><small>{data.missing ? `${data.missing.toLocaleString()} missing values` : "Cleaned & ready for analysis"}</small></article>
                </section>

                <section id="visualizations" className="visual-grid" aria-label="Dataset visualizations">
                  <article className="panel visual-panel">
                    <div className="panel-heading"><div><span className="panel-kicker">VISUALIZATIONS</span><h2>{categoryColumn && chartValueKey ? `${formatColumnLabel(categoryColumn.name)}-wise ${revenue ? "Revenue" : formatColumnLabel(chartValueKey)}` : "Dataset overview"}</h2></div><span className="panel-symbol blue-symbol">▥</span></div>
                    <Chart rows={chartRows} currency={Boolean(revenue)} />
                  </article>
                  <article className="panel visual-panel">
                    <div className="panel-heading"><div><span className="panel-kicker">DISTRIBUTION</span><h2>{revenue ? "Revenue distribution" : categoryColumn ? `${categoryColumn.name} distribution` : "Field distribution"}</h2></div><span className="panel-symbol violet-symbol">◷</span></div>
                    <DistributionChart rows={chartRows} currency={Boolean(revenue)} />
                  </article>
                </section>

                <section className="detail-grid">
                  <article id="datasets" className="panel preview-panel">
                    <div className="panel-heading"><div><span className="panel-kicker">DATASET</span><h2>Dataset preview <span className="filename-inline">({data.name})</span></h2></div><span className="subtle-count">First {data.preview.length} rows</span></div>
                    <Table rows={data.preview} />
                    <div className="column-list">
                      <span className="panel-kicker">FIELDS</span>
                      {data.columns.map((column) => <span className="column-chip" key={column.name}><strong>{column.name}</strong><small>{column.type}</small></span>)}
                    </div>
                  </article>

                  <article className="panel insights-panel">
                    <div className="panel-heading"><div><span className="panel-kicker">DATA PROFILE</span><h2>AI insights</h2></div><span className="panel-symbol violet-symbol">✦</span></div>
                    <ul className="insight-list">
                      <li><span>✓</span><p><strong>{data.rows.toLocaleString()} records</strong> across {data.columns.length} fields are ready to explore.</p></li>
                      <li><span>✓</span><p>{data.missing ? <><strong>{data.missing.toLocaleString()} missing values</strong> detected across the dataset.</> : "No missing values detected in the dataset."}</p></li>
                      <li><span>✓</span><p>{data.duplicates ? <><strong>{data.duplicates.toLocaleString()} duplicate rows</strong> may need review.</> : "No duplicate rows detected."}</p></li>
                      {revenue?.top_category && <li><span>✓</span><p><strong>{revenue.top_category}</strong> has the highest {revenue.label.toLowerCase()} at {formatCurrency(revenue.top_category_total)}.</p></li>}
                      {!revenue && topGroup && categoryColumn && <li><span>✓</span><p><strong>{topGroup.label}</strong> is the most frequent value for {categoryColumn.name} ({topGroup.count.toLocaleString()} rows).</p></li>}
                    </ul>
                    <p className="insight-footnote">Summary metrics and charts use the full dataset. The table shows a preview of the first rows.</p>
                  </article>
                </section>

                <section className="advanced-section">
                  <div className="section-title"><div><span className="eyebrow">MORE TOOLS</span><h2>Explore further</h2></div><p>Optional tools for forecasting, outliers, and document-grounded answers.</p></div>
                  <div className="advanced-grid">
                    <article id="predictions" className="panel tool-panel">
                      <div className="tool-title"><span className="tool-icon violet">↗</span><div><h3>Forecast</h3><span>Time-series baseline</span></div></div>
                      <p className="panel-description">Fit a linear trend and evaluate it on a chronological holdout before forecasting.</p>
                      {dateColumns.length ? (
                        <form onSubmit={forecast} className="tool-form">
                          <label>Date column<select value={forecastDate} onChange={(e) => setForecastDate(e.target.value)} required>{dateColumns.map((column) => <option key={column.name} value={column.name}>{column.name}</option>)}</select></label>
                          <label>Numeric target<select value={forecastTarget} onChange={(e) => setForecastTarget(e.target.value)} required><option value="" disabled>Select target</option>{numericColumns.map((column) => <option key={column.name} value={column.name}>{column.name}</option>)}</select></label>
                          <label>Periods ahead<input type="number" min="1" max="90" value={horizon} onChange={(e) => setHorizon(e.target.value)} required /></label>
                          <button className="button-secondary" disabled={busy || !forecastTarget}>Run forecast</button>
                        </form>
                      ) : <p className="tool-empty">No date field detected. Upload a dataset with dates to forecast.</p>}
                      {forecastResult && <div className="tool-result"><p>Holdout MAE <strong>{forecastResult.mae.toFixed(2)}</strong> · RMSE <strong>{forecastResult.rmse.toFixed(2)}</strong></p><Chart rows={forecastResult.predictions} /><Table rows={forecastResult.predictions} /></div>}
                    </article>

                    <article className="panel tool-panel">
                      <div className="tool-title"><span className="tool-icon amber">⌁</span><div><h3>Anomaly detection</h3><span>Isolation Forest</span></div></div>
                      <p className="panel-description">Find unusual patterns in complete numeric rows. Review flagged records before acting on them.</p>
                      <button className="button-secondary" onClick={findAnomalies} disabled={busy || numericColumns.length === 0 || data.rows < 20}>Find anomalies</button>
                      {!numericColumns.length && <p className="tool-empty">No numeric fields are available in this dataset.</p>}
                      {numericColumns.length > 0 && data.rows < 20 && <p className="tool-empty">At least 20 complete numeric rows are needed for anomaly detection.</p>}
                      {anomalyResult && <div className="tool-result"><p>Flagged <strong>{anomalyResult.anomaly_count}</strong> of {anomalyResult.checked_rows} complete rows; excluded {anomalyResult.excluded_rows} incomplete rows.</p><Table rows={anomalyResult.anomalies.map((item) => ({ row_number: item.row_number, score: item.score, ...item.values }))} /></div>}
                    </article>

                    <article id="documents" className="panel tool-panel">
                      <div className="tool-title"><span className="tool-icon blue">▧</span><div><h3>Document insights</h3><span>Answers with citations</span></div></div>
                      <p className="panel-description">Add text, Markdown, or a text-based PDF to ground answers in your business definitions.</p>
                      <form onSubmit={uploadDocument} className="tool-form">
                        <label className="file-picker">Choose a document<input aria-label="Business document" type="file" accept=".txt,.md,.pdf" disabled={busy} required onChange={(e) => setDocumentFile(e.target.files[0])} /></label>
                        <button className="button-secondary" disabled={busy || !documentFile}>Add document</button>
                      </form>
                      <form onSubmit={askDocuments} className="tool-form">
                        <label>Ask about your documents<input aria-label="Document question" value={ragQuestion} onChange={(e) => setRagQuestion(e.target.value)} placeholder="What does gross margin mean?" minLength={3} maxLength={500} required /></label>
                        <button className="button-secondary" disabled={busy || ragQuestion.trim().length < 3}>Ask documents</button>
                      </form>
                      {ragResult && <div className="tool-result"><p>{ragResult.answer}</p><ul className="source-list">{ragResult.sources.map((source, i) => <li key={`${source.citation}-${i}`}>{source.citation}</li>)}</ul></div>}
                    </article>
                  </div>
                </section>
                <footer className="page-footer">DataMind AI <span>Private workspace · Dataset files, versions, chat history and reports are persisted.</span></footer>
              </>
            )}
            </>
            ) : activeSection === "analyst" ? (
              <section className="page-heading analyst-page-heading">
                <div><h1>AI Analyst</h1><p>Ask questions about your dataset and review evidence-backed answers.</p></div>
              </section>
            ) : (
              <WorkspacePage
                activeSection={activeSection} data={data} upload={upload} busy={busy}
                numericColumns={numericColumns} dateColumns={dateColumns} completeness={completeness}
                forecastDate={forecastDate} setForecastDate={setForecastDate}
                forecastTarget={forecastTarget} setForecastTarget={setForecastTarget}
                horizon={horizon} setHorizon={setHorizon} forecast={forecast} forecastResult={forecastResult}
                findAnomalies={findAnomalies} anomalyResult={anomalyResult} onNavigate={navigateFromScreen}
                datasets={datasets} selectDataset={selectDataset} cleaningMode={cleaningMode}
                setCleaningMode={setCleaningMode} removeDuplicates={removeDuplicates}
                setRemoveDuplicates={setRemoveDuplicates} fillValue={fillValue}
                setFillValue={setFillValue} applyCleaning={applyCleaning} versions={versions}
                user={user} logout={logout} reports={reports} reportType={reportType}
                setReportType={setReportType} createReport={createReport}
                downloadReport={downloadReport}
              />
            )}
          </main>

          {chatMaximized && <button type="button" className="analyst-backdrop" aria-label="Close expanded AI Analyst" onClick={() => setChatMaximized(false)} />}
          {(activeSection === "overview" || activeSection === "analyst") && <aside
            id="analyst"
            className={`analyst-rail ${activeSection === "analyst" ? "analyst-page" : ""}${chatMinimized ? " minimized" : ""}${chatMaximized ? " expanded" : ""}`}
            aria-label="AI Analyst"
            role={chatMaximized ? "dialog" : undefined}
            aria-modal={chatMaximized || undefined}
            aria-labelledby="analyst-heading"
          >
            <div className="rail-heading">
              <div><span className="assistant-avatar">✦</span><span><strong id="analyst-heading">AI Analyst</strong><small><i /> {data ? "Online" : "Ready when you are"}</small></span></div>
              <div className="rail-actions">
                <button
                  type="button"
                  className="rail-control"
                  aria-label={chatMinimized ? "Restore chat panel" : "Minimize chat panel"}
                  title={chatMinimized ? "Restore chat panel" : "Minimize chat panel"}
                  onClick={() => {
                    setChatMinimized((current) => !current);
                    setChatMaximized(false);
                  }}
                ><Minus size={16} aria-hidden="true" /></button>
                <button
                  type="button"
                  className="rail-control"
                  aria-label={chatMaximized ? "Restore chat panel size" : "Maximize chat panel"}
                  title={chatMaximized ? "Restore size" : "Maximize"}
                  aria-expanded={chatMaximized}
                  onClick={() => {
                    setChatMaximized((current) => !current);
                    setChatMinimized(false);
                  }}
                >{chatMaximized ? <Minimize2 size={15} aria-hidden="true" /> : <Maximize2 size={15} aria-hidden="true" />}</button>
              </div>
            </div>
            <div className="rail-body">
              {!data ? (
                <div className="rail-empty"><span className="assistant-avatar">✦</span><div><strong>Ask your data anything</strong><p>Upload a dataset to start a conversation with evidence-backed answers.</p></div></div>
              ) : (
                <>
                  {!chat.length && <div className="rail-empty"><span className="assistant-avatar">✦</span><div><strong>What would you like to know?</strong><p>Ask a business question in plain language. Answers include the SQL and result rows.</p></div></div>}
                  <div className="conversation">
                    {chat.map((message, i) => (
                      <article key={i} className="answer-card">
                        <div className="user-question"><span className="question-avatar">M</span><p>{message.question}</p></div>
                        <div className="answer-copy">
                          <span className="assistant-avatar small">✦</span>
                          <div className="analysis-result">
                            <header className="analysis-result-heading">
                              <Sparkles aria-hidden="true" size={16} />
                              <div><h3>DataMind AI — Analysis Result</h3><span>{message.dataset_name || data?.name} · {message.question}</span></div>
                            </header>
                            <AnalysisMetrics summary={message.summary} />
                            <div className="analysis-answer-copy"><ReactMarkdown remarkPlugins={[remarkGfm]}>{message.answer || ""}</ReactMarkdown></div>
                            {message.chart && message.chart.type !== "none" && (
                              <section className="analysis-result-section">
                                <h4><BarChart3 aria-hidden="true" size={14} />{message.chart.y_label ? `${formatColumnLabel(message.chart.y_label)} by ${formatColumnLabel(message.chart.x_label || "Category")}` : "Interactive chart"}</h4>
                                <AnalysisChart chart={message.chart} />
                              </section>
                            )}
                            <section className="analysis-result-section">
                              <h4><Table2 aria-hidden="true" size={14} />Dataset preview</h4>
                              <Table rows={message.table?.columns?.length
                                ? (message.table.rows || []).map((values) => Object.fromEntries(message.table.columns.map((column, index) => [column, values[index]])))
                                : message.rows || []} />
                              {message.table?.total_rows > 10 && <small className="analysis-table-count">Showing 10 of {message.table.total_rows.toLocaleString("en-IN")} result rows.</small>}
                            </section>
                            {message.insights?.length > 0 && (
                              <section className="analysis-result-section">
                                <h4><Lightbulb aria-hidden="true" size={14} />AI Insights</h4>
                                <ul className="analysis-insights">{message.insights.map((insight, index) => <li key={`${index}-${insight}`}>{insight}</li>)}</ul>
                              </section>
                            )}
                            <details className="sql-details"><summary>View query and full result rows</summary><pre>{message.sql}</pre><Table rows={message.rows || []} /></details>
                          </div>
                        </div>
                      </article>
                    ))}
                  </div>
                  {!chat.length && <div className="quick-prompts">
                    <button type="button" onClick={() => setQuestion("Summarize this dataset")}>✦ Summarize dataset</button>
                    <button type="button" onClick={() => setQuestion("Which category has the highest value?")}>↗ Find top category</button>
                    <button type="button" onClick={() => setQuestion("Are there any patterns in this data?")}>▥ Find patterns</button>
                  </div>}
                </>
              )}
            </div>
            <form onSubmit={ask} className="question-form">
              <input aria-label="Question" value={question} onChange={(e) => setQuestion(e.target.value)} placeholder={data ? "Ask anything about your data…" : "Upload a dataset to ask"} minLength={3} maxLength={500} required disabled={!data || busy} />
              <button className="button-primary ask-button" aria-label="Send question" disabled={!data || busy || question.trim().length < 3}>➤</button>
            </form>
            <p className="privacy-hint">{data ? "Answers show their SQL and use only your authorized dataset." : "Sign in to access your private datasets."}</p>
          </aside>}
        </div>
      </div>
    </div>
  );
}

const root = import.meta.hot?.data.root || createRoot(document.getElementById("root"));
if (import.meta.hot) import.meta.hot.data.root = root;
root.render(<App />);
