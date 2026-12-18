import { useState, type ReactNode, useEffect } from "react";
import { ChartSource, Chart, pretty, count, inr, useData } from "./Charts";
import Cohorts from "./Cohorts";
import Explore from "./Explore";
import SqlWorkspace from "./SqlWorkspace";
import Advanced from "./Advanced";
import Credit from "./Credit";
import Simulator from "./Simulator";
import LoanBreakdown from "./LoanBreakdown";
import "./finance.css";
type Metric = { value: string | null; n: string; d: string | null };
type Monthly = {
  month: string;
  applications: number;
  disbursed: string;
  scheduled: string;
  collected: string;
};
type Result = {
  registry: string[][];
  metrics: Record<string, Metric>;
  prior: Record<string, Metric>;
  monthly: Monthly[];
  mix: Record<string, string>;
  review: { delta: string | null; advice: string };
  status: Record<string, number>;
  aging: { band: string; accounts: number; overdue: string }[];
  filters: Record<string, string>;
  options: Record<string, string[]>;
  snapshot: string;
  as_of: string;
  start: string;
  end: string;
  refreshed: string;
  lenders: { name: string; amount: string; share: number }[];
  hhi: number | null;
  distinct: number | null;
  repeat: number | null;
  lender_masked?: boolean;
  paid_late: number;
  latency: number[];
  scheduled_remaining: string;
  movement: {
    previous: string;
    current: string;
    ages: number[];
    transitions: { band: string; total: number; counts: number[] }[];
    vintage: { month: string; size: number; rates: (number | null)[] }[];
  };
  requested: string;
  approved_requested: string;
  conversion: number | null;
};
function format(value: string | null | undefined, unit: string) {
  if (value == null) return "—";
  return unit === "INR"
    ? inr(value, 2)
    : count(value) + (unit === "%" ? "%" : "");
}
function Figures({ data: d, ids }: { data: Result; ids: string[] }) {
  return (
    <div className="numbers">
      {ids.map((id) => {
        const [, label, unit, help] = d.registry.find((x) => x[0] === id)!;
        const m = d.metrics[id];
        return (
          <article key={id}>
            <small>{label}</small>
            <b>{format(m.value, unit)}</b>
            <details>
              <summary>
                {id === "M10"
                  ? "Comparison basis"
                  : "Prior " + format(d.prior[id]?.value, unit)}
              </summary>
              {help}
              {m.d !== null && (
                <p>
                  {count(m.n)} / {count(m.d)}
                </p>
              )}
            </details>
          </article>
        );
      })}
    </div>
  );
}
function MonthlyTable({ d, query }: { d: Result; query: string }) {
  return (
    <article>
      <div className="version">
        <h2>Monthly breakdown</h2>
        <div className="actions">
          {["csv", "xlsx"].map((k) => (
            <a key={k} href={"/api/v1/analytics/export/" + k + "?" + query}>
              {k.toUpperCase()} ↓
            </a>
          ))}
        </div>
      </div>
      <p>
        Applications by submission date, loans by issue date, payments by
        installment due month. All amounts in INR.
      </p>
      <div
        className="table"
        tabIndex={0}
        role="region"
        aria-label="Monthly breakdown"
      >
        <table>
          <thead>
            <tr>
              {[
                "Month",
                "Applications",
                "Disbursed",
                "Scheduled",
                "Collected",
                "Collection rate",
              ].map((h) => (
                <th key={h}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {d.monthly.map((m) => (
              <tr key={m.month}>
                <td>{m.month}</td>
                <td>{m.applications}</td>
                <td>{inr(m.disbursed, 2)}</td>
                <td>{inr(m.scheduled, 2)}</td>
                <td>{inr(m.collected, 2)}</td>
                <td>
                  {+m.scheduled
                    ? count((100 * +m.collected) / +m.scheduled) + "%"
                    : "—"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </article>
  );
}
function Movement({ data: m }: { data: Result["movement"] }) {
  return (
    <>
      <article>
        <h2>Month-end transitions</h2>
        <p>
          {m.previous} to {m.current}. Each row follows loans issued by the
          first cutoff. Percentages use the row total, including settled
          accounts in Current.
        </p>
        {m.transitions.some((t) => t.total) ? (
          <div className="table">
            <table>
              <thead>
                <tr>
                  <th>From / to</th>
                  {m.transitions.map((t) => (
                    <th key={t.band}>{t.band}</th>
                  ))}
                  <th>Loans</th>
                </tr>
              </thead>
              <tbody>
                {m.transitions.map((t) => (
                  <tr key={t.band}>
                    <th>{t.band}</th>
                    {t.counts.map((c, i) => (
                      <td key={i}>
                        {t.total
                          ? c + " (" + count((c * 100) / t.total) + "%)"
                          : "-"}
                      </td>
                    ))}
                    <td>{t.total}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p>No comparable month ends in this selection.</p>
        )}
      </article>
      <article>
        <h2>Delinquency by loan vintage</h2>
        <p>
          Share of each origination cohort at least 30 days overdue at each
          month end after issue. A dash means that month has not finished.
        </p>
        {m.vintage.length ? (
          <div className="table">
            <table>
              <thead>
                <tr>
                  <th>Issued</th>
                  <th>Loans</th>
                  {m.ages.map((n) => (
                    <th key={n}>Month {n}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {m.vintage.map((v) => (
                  <tr key={v.month}>
                    <td>{v.month}</td>
                    <td>{v.size}</td>
                    {v.rates.map((rate, i) => (
                      <td
                        key={i}
                        style={{
                          backgroundColor:
                            rate === null
                              ? "transparent"
                              : "rgba(204,129,36," + rate / 300 + ")",
                        }}
                      >
                        {rate === null ? "-" : rate + "%"}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p>No loans issued in this period.</p>
        )}
      </article>
    </>
  );
}
function Management({
  data: d,
  query,
  onPick,
}: {
  data: Result;
  query: string;
  onPick: (category: string) => void;
}) {
  const current = d.metrics.M07,
    prior = d.prior.M07;
  return (
    <article>
      <div className="version">
        <h2>Portfolio review</h2>
        <div className="actions">
          {["csv", "xlsx"].map((k) => (
            <a
              key={k}
              href={
                "/api/v1/analytics/brief/" +
                k +
                "?snapshot=" +
                d.snapshot +
                (query ? "&" + query : "")
              }
            >
              Summary {k.toUpperCase()}
            </a>
          ))}
        </div>
      </div>
      <p>
        Select a loan category to update the full dashboard and its reports.
      </p>
      <div className="actions">
        {Object.entries(d.mix).map(([key, amount]) => (
          <button
            className="light"
            key={key}
            aria-pressed={d.filters.category === key}
            onClick={() => onPick(key)}
          >
            {pretty(key)} {inr(amount)}
          </button>
        ))}
        {d.filters.category && (
          <button className="light" onClick={() => onPick("")}>
            Clear category
          </button>
        )}
      </div>
      <h3>Collection evidence</h3>
      <p>
        {inr(current.n, 2)} collected against {inr(current.d || "0", 2)}{" "}
        scheduled.{" "}
        {current.value === null
          ? "No rate available."
          : "Collection rate " + current.value + "%."}
        {d.review.delta !== null &&
          " Prior period " +
            prior.value +
            "%. Change " +
            (+d.review.delta > 0 ? "+" : "") +
            d.review.delta +
            " percentage points."}
      </p>
      <p>{d.review.advice}</p>
      <small>
        Simulated INR portfolio | {d.start} to {d.end}
      </small>
    </article>
  );
}
const blank = { start: "", end: "", region: "", category: "", lender: "" };
export default function Portfolio({
  user,
  imports,
}: {
  user: { role: string; csrf: string; permissions: string[] };
  imports: ReactNode;
}) {
  const importer = user.permissions.includes("import");
  const [view, open] = useState("Overview");
  const [filters, change] = useState(blank);
  const [base, init] = useState<Result>();
  const query = new URLSearchParams(
    Object.entries(filters).filter(([, v]) => v),
  ).toString();
  const { data: d, error, retry } = useData<Result>("analytics/loans?" + query);
  useEffect(() => {
    if (d && !query) init(d);
  }, [d, query]);
  const menu = [
    "Overview",
    "Loans",
    "Borrowers",
    "Lenders",
    "Repayments",
    ...(user.role === "manager" ? [] : ["Explore data"]),
    ...(["analyst", "risk", "admin"].includes(user.role)
      ? ["Credit risk"]
      : []),
    "EMI calculator",
    ...(importer ? ["Advanced ML", "SQL workspace", "Imports"] : []),
  ];
  const months = d?.monthly.map((x) => x.month);
  const chart = (
    key: "disbursed" | "scheduled" | "collected",
    type = "bar",
  ) => ({
    x: months,
    y: d?.monthly.map((x) => Number(x[key])),
    type,
    name: pretty(key),
    mode: "lines+markers",
  });
  return (
    <div className="workspace">
      <div className="switches" role="group" aria-label="Portfolio pages">
        {menu.map((x) => (
          <button key={x} aria-pressed={x === view} onClick={() => open(x)}>
            {x}
          </button>
        ))}
      </div>
      {view === "Advanced ML" ? (
        <Advanced csrf={user.csrf} />
      ) : view === "SQL workspace" ? (
        <SqlWorkspace csrf={user.csrf} />
      ) : view === "Imports" ? (
        imports
      ) : view === "Credit risk" ? (
        <Credit user={user} />
      ) : view === "EMI calculator" ? (
        <Simulator csrf={user.csrf} />
      ) : (
        <>
          <div className="version">
            <h1>{view === "Overview" ? "Loan portfolio" : view}</h1>
            <span className="source">Synthetic · INR</span>
          </div>
          {base && (
            <>
              <p>
                Snapshot {base.snapshot.slice(0, 8)} · Data through {base.as_of}{" "}
                · Refreshed{" "}
                {new Date(base.refreshed).toLocaleDateString("en-IN")}
              </p>
              <div className="filter">
                {(["start", "end"] as const).map((k) => (
                  <label key={k}>
                    {k === "start" ? "From" : "Through"}
                    <input
                      type="date"
                      max={base.as_of}
                      value={filters[k] || base[k]}
                      onChange={(e) =>
                        change({
                          ...base.filters,
                          start: base.start,
                          end: base.end,
                          ...Object.fromEntries(
                            Object.entries(filters).filter(([, v]) => v),
                          ),
                          [k]: e.target.value,
                          category: filters.category,
                          region: filters.region,
                          lender: filters.lender,
                        })
                      }
                    />
                  </label>
                ))}
                {(["category", "region", "lender"] as const).map((k) => (
                  <label key={k}>
                    {pretty(k)}
                    <select
                      value={filters[k]}
                      onChange={(e) =>
                        change({ ...filters, [k]: e.target.value })
                      }
                    >
                      <option value="">All</option>
                      {base.options[k].map((x) => (
                        <option key={x} value={x}>
                          {pretty(x)}
                        </option>
                      ))}
                    </select>
                  </label>
                ))}
                <button className="light" onClick={() => change(blank)}>
                  Reset
                </button>
              </div>
              {filters.lender && (
                <p>
                  Only funded applications have a lender. Approval rates in this
                  subset exclude unfunded requests.
                </p>
              )}
            </>
          )}
          {error ? (
            <p role="alert">
              {error}{" "}
              <button className="light" onClick={retry}>
                Try again
              </button>
            </p>
          ) : !d ? (
            <p role="status">Opening financial snapshot…</p>
          ) : view === "Borrowers" || view === "Lenders" ? (
            <Cohorts
              view={view}
              query={query}
              snapshot={d.snapshot}
              start={d.start}
              end={d.end}
              pick={(value) =>
                change({
                  ...filters,
                  [view === "Borrowers" ? "category" : "lender"]: value,
                })
              }
            />
          ) : view === "Explore data" ? (
            <Explore
              start={d.start}
              through={d.end}
              query={query}
              importer={importer}
            />
          ) : (
            <ChartSource.Provider value={"Simulated loans | Through " + d.end}>
              <p>
                {d.start} → {d.end} · Balances as of the end date. Prior values
                use the preceding period of equal length.
              </p>
              {view === "Overview" &&
                ["admin", "manager", "analyst"].includes(user.role) && (
                  <Management
                    data={d}
                    query={query}
                    onPick={(category) => change({ ...filters, category })}
                  />
                )}
              {view === "Overview" && (
                <>
                  <Figures
                    data={d}
                    ids={[
                      "M01",
                      "M11",
                      "M03",
                      "M07",
                      "M02",
                      "M04",
                      "M06",
                      "M09",
                      "M05",
                      "M08",
                      "M10",
                    ]}
                  />
                  <Chart
                    title="Monthly disbursements and collections (₹)"
                    data={[chart("disbursed"), chart("collected", "scatter")]}
                  />
                  <div className="pair">
                    <Chart
                      title="Application decisions"
                      data={[
                        {
                          type: "bar",
                          x: Object.keys(d.status),
                          y: Object.values(d.status),
                        },
                      ]}
                    />
                    <Chart
                      title="Disbursed by category (₹)"
                      data={[
                        {
                          type: "bar",
                          x: Object.keys(d.mix),
                          y: Object.values(d.mix).map(Number),
                        },
                      ]}
                    />
                  </div>
                </>
              )}
              {view === "Loans" && (
                <>
                  <Figures data={d} ids={["M02", "M03", "M01", "M04"]} />
                  <LoanBreakdown query={query} snapshot={d.snapshot} />
                  <article>
                    <h2>Application cohort</h2>
                    <p>
                      Requested {inr(d.requested)} · Requested on approved
                      applications {inr(d.approved_requested)} · Funded{" "}
                      {format(d.conversion?.toString(), "%")}
                    </p>
                    <p>
                      Decision time · Median {d.latency[0] ?? "—"} days · 90th
                      percentile {d.latency[1] ?? "—"} days
                    </p>
                    <p>
                      Through {d.end} ·{" "}
                      {d.distinct === null ? "Hidden" : count(d.distinct)}{" "}
                      distinct borrowers ·{" "}
                      {d.repeat === null ? "Hidden" : count(d.repeat)} repeat
                      borrowers
                    </p>
                  </article>
                  <Chart
                    title="Funding by lender (₹)"
                    data={[
                      {
                        type: "bar",
                        x: d.lenders.map((x) => x.name),
                        y: d.lenders.map((x) => +x.amount),
                      },
                    ]}
                  />
                  <article>
                    <h2>Funding concentration</h2>
                    {d.lender_masked && (
                      <p>Small groups and their concentration are hidden.</p>
                    )}
                    <p>
                      HHI {d.hhi ?? "—"} · Sum of squared funding shares, on a
                      0–1 scale.
                    </p>
                    <div className="table">
                      <table>
                        <thead>
                          <tr>
                            <th>Lender</th>
                            <th>Funded</th>
                            <th>Share</th>
                          </tr>
                        </thead>
                        <tbody>
                          {d.lenders.map((x) => (
                            <tr key={x.name}>
                              <td>{x.name}</td>
                              <td>{inr(x.amount)}</td>
                              <td>{x.share}%</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </article>
                </>
              )}
              {view === "Repayments" && (
                <>
                  <Figures data={d} ids={["M05", "M08", "M06", "M07", "M09"]} />
                  <Chart
                    title="Scheduled vs collected by due month (₹)"
                    data={[chart("scheduled"), chart("collected")]}
                  />
                  <article>
                    <h2>Days past due</h2>
                    <p>
                      Scheduled balance {inr(d.scheduled_remaining, 2)} includes
                      future interest. Each loan falls into its oldest unpaid
                      band. {d.paid_late} period installments were paid late.
                      The 90+ rate is a research proxy.
                    </p>
                    <table>
                      <thead>
                        <tr>
                          <th>Days</th>
                          <th>Loans</th>
                          <th>Overdue</th>
                        </tr>
                      </thead>
                      <tbody>
                        {d.aging.map((x) => (
                          <tr key={x.band}>
                            <td>{x.band}</td>
                            <td>{x.accounts}</td>
                            <td>{inr(x.overdue, 2)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </article>
                  <Movement data={d.movement} />
                </>
              )}
              <MonthlyTable d={d} query={query} />
              {importer && (
                <article>
                  <div className="version">
                    <h2>Portfolio reports</h2>
                    <div className="actions">
                      <a href={"/api/v1/reports/portfolio/xlsx?" + query}>
                        Excel workbook
                      </a>
                      <a href={"/api/v1/reports/portfolio/zip?" + query}>
                        Power BI data
                      </a>
                    </div>
                  </div>
                  <p>
                    Uses the current snapshot and filters. The website funnel
                    follows the date range only. Power BI data includes CSV
                    tables for local import.
                  </p>
                </article>
              )}
            </ChartSource.Provider>
          )}
        </>
      )}
    </div>
  );
}
