import { useState } from "react";
import { ChartSource, Chart, useData, pretty, count } from "./Charts";
type Data = {
  import_version?: string;
  start?: string;
  end?: string;
  rows: number;
  sampled: number;
  fields: string[];
  stats: Record<string, number | null>;
  counts: number[];
  edges: number[];
  categories: Record<string, number>;
  category_total: number;
  ranked_categories: { label: string; count: number }[];
  trend: Record<string, number>;
  corr: (number | null)[][];
  sample: Record<string, number[]>;
};
const columns: Record<string, string[]> = {
  loans: ["principal", "term_months", "rate_pct"],
  applications: ["requested", "term_months", "decision_days"],
  reviewed: ["amount"],
};
export default function Explore({
  through,
  start,
  query,
  importer,
}: {
  through: string;
  start: string;
  query: string;
  importer: boolean;
}) {
  const [dataset, setName] = useState("loans"),
    [column, choose] = useState("principal"),
    [bins, setBins] = useState("12"),
    [method, setMethod] = useState("pearson");
  const {
    data: d,
    error,
    retry,
  } = useData<Data>(
    "analytics/eda?" +
      query +
      "&" +
      new URLSearchParams({ dataset, column, bins, method }),
  );
  const other = d?.fields?.find((x) => x !== column);
  return (
    <ChartSource.Provider
      value={
        (dataset === "reviewed"
          ? "Published transactions"
          : "Simulated " + dataset) +
        " | " +
        start +
        " to " +
        through
      }
    >
      <article>
        <div className="filter">
          <label>
            Dataset
            <select
              value={dataset}
              onChange={(e) => {
                setName(e.target.value);
                choose(columns[e.target.value][0]);
              }}
            >
              {Object.keys(columns)
                .filter((x) => x !== "reviewed" || importer)
                .map((x) => (
                  <option key={x} value={x}>
                    {x === "reviewed" ? "My published import" : pretty(x)}
                  </option>
                ))}
            </select>
          </label>
          <label>
            Field
            <select value={column} onChange={(e) => choose(e.target.value)}>
              {columns[dataset].map((x) => (
                <option key={x} value={x}>
                  {pretty(x)}
                </option>
              ))}
            </select>
          </label>
          <label>
            Histogram bins
            <select value={bins} onChange={(e) => setBins(e.target.value)}>
              {[5, 8, 12, 20, 30, 40, 50].map((n) => (
                <option key={n}>{n}</option>
              ))}
            </select>
          </label>
          <label>
            Correlation
            <select value={method} onChange={(e) => setMethod(e.target.value)}>
              <option value="pearson">Pearson</option>
              <option value="spearman">Spearman</option>
            </select>
          </label>
        </div>
        {error ? (
          <p role="alert">
            {error}{" "}
            <button className="light" onClick={retry}>
              Try again
            </button>
          </p>
        ) : !d ? (
          <p role="status">Reading snapshot…</p>
        ) : !d.rows ? (
          <p>
            No matching records. Widen the period or publish a reviewed file.
          </p>
        ) : (
          <>
            <p>
              {count(d.rows)} rows · Missing values excluded per statistic.
              Scatter and box plots use {count(d.sampled)} complete rows.
            </p>
            {dataset === "reviewed" && d.import_version && (
              <div className="version">
                <strong>Monthly transactions</strong>
                {["csv", "xlsx"].map((kind) => (
                  <a
                    key={kind}
                    download
                    href={
                      "/api/v1/analytics/reviewed/" +
                      kind +
                      "?" +
                      new URLSearchParams({
                        version: d.import_version!,
                        start: d.start!,
                        end: d.end!,
                      })
                    }
                  >
                    Download {kind.toUpperCase()}
                  </a>
                ))}
              </div>
            )}
            <div className="stats">
              {Object.entries(d.stats).map(([k, x]) => (
                <div key={k}>
                  <small>{pretty(k)}</small>
                  <b>{x === null ? "—" : count(x)}</b>
                </div>
              ))}
            </div>
          </>
        )}
      </article>
      {d && d.rows > 0 && (
        <div className="pair">
          <Chart
            title={pretty(column) + " distribution"}
            data={[
              {
                type: "bar",
                x: d.counts.map((_, i) => (d.edges[i] + d.edges[i + 1]) / 2),
                y: d.counts,
              },
            ]}
          />
          <Chart
            title="Quartiles and outliers"
            data={[
              {
                type: "box",
                y: d.sample[column],
                name: pretty(column),
                boxpoints: "outliers",
              },
            ]}
          />
          <Chart
            title="Average by month"
            data={[
              {
                type: "scatter",
                x: Object.keys(d.trend),
                y: Object.values(d.trend),
              },
            ]}
          />
          {dataset === "reviewed" ? (
            <article>
              <h2>Top sources</h2>
              <p>
                Showing {d.ranked_categories.length} of{" "}
                {count(d.category_total)} sources by transaction count.
              </p>
              <div className="source-ranks">
                {d.ranked_categories.map((r) => (
                  <div key={r.label}>
                    <bdi>{r.label || "Unknown"}</bdi>
                    <meter
                      aria-label={"Transactions from " + r.label}
                      min={0}
                      max={d.rows}
                      value={r.count}
                    />
                    <strong>{count(r.count)}</strong>
                  </div>
                ))}
              </div>
              <small>
                Published transactions | {d.start} to {d.end}
              </small>
            </article>
          ) : (
            <Chart
              title="Category counts"
              data={[
                {
                  type: "bar",
                  x: Object.keys(d.categories).slice(0, 20),
                  y: Object.values(d.categories).slice(0, 20),
                },
              ]}
            />
          )}
          {other && (
            <>
              <Chart
                title={pretty(column) + " vs " + pretty(other)}
                data={[
                  {
                    type: "scatter",
                    mode: "markers",
                    x: d.sample[column],
                    y: d.sample[other],
                    marker: { opacity: 0.42, size: 6 },
                  },
                ]}
              />
              <Chart
                title={pretty(method) + " correlation"}
                data={[
                  {
                    type: "heatmap",
                    x: d.fields,
                    y: d.fields,
                    z: d.corr,
                    zmin: -1,
                    zmax: 1,
                    colorscale: [
                      [0, "#be6141"],
                      [0.5, "#f6faf8"],
                      [1, "#08796f"],
                    ],
                  },
                ]}
              />
              <p>Association alone does not establish causation.</p>
            </>
          )}
        </div>
      )}
    </ChartSource.Provider>
  );
}
