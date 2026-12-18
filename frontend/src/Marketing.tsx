import { useState, type FormEvent } from "react";
import { useData, Chart, ChartSource, count, inr, pretty } from "./Charts";
import { Evidence, Findings, Draft, type User } from "./Evidence";
import "./marketing.css";

type Series = Record<string, number>;
type Row = Record<string, string | number | null>;
type Dashboard = {
  version: string;
  filters: object;
  stats: Series;
  stages: Row[];
  cohorts: Row[];
  campaigns: Row[];
  daily: Series;
  monthly: Series;
  devices: Series;
  sources: Series;
};
type Complaints = {
  sample: number;
  issue: Series;
  product: Series;
  response: Series;
  terms: Row[];
  timeline: {
    period_month: string;
    issue: string;
    product: string;
    complaints: number;
  }[];
};
const end = "2026-12-01";
const pct = (n: number | null) => (n == null ? "—" : count(n) + "%");
function fmt(key: string, n: Row[string]) {
  if (n == null) return "—";
  if (typeof n === "string") return pretty(n);
  if (key === "overall" || key === "conversion") return pct(n);
  if (key === "spend" || key === "cac") return inr(n, 2);
  if (key === "score") return n.toFixed(4);
  return count(n);
}
export function Table({ rows }: { rows: Row[] }) {
  if (!rows.length) return <p>No data in this selection.</p>;
  const keys = Object.keys(rows[0]);
  return (
    <div className="table" tabIndex={0}>
      <table>
        <thead>
          <tr>
            {keys.map((k) => (
              <th key={k}>
                {k === "cac"
                  ? "CAC (est.)"
                  : k === "conversion" && keys.includes("lost")
                    ? "From prior"
                    : pretty(k)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              {keys.map((k) => (
                <td key={k}>{fmt(k, r[k])}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
function Bars({ title, series }: { title: string; series: Series }) {
  return (
    <Chart
      title={title}
      data={[
        {
          type: "bar",
          x: Object.keys(series).map(pretty),
          y: Object.values(series),
        },
      ]}
    />
  );
}
function Range({
  onChange,
  complaints = false,
}: {
  onChange: (q: string) => void;
  complaints?: boolean;
}) {
  const begin = complaints ? "2025-12-02" : "2024-12-02";
  const options = complaints
    ? ["all", "Personal", "Education", "Vehicle", "Business"]
    : ["all", "email", "search", "social"];
  function apply(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const q = new URLSearchParams();
    new FormData(e.currentTarget).forEach((v, k) => q.set(k, String(v)));
    onChange(q.toString());
  }
  return (
    <form className="filter" onSubmit={apply} onReset={() => onChange("")}>
      <label>
        From
        <input
          type="date"
          name="start"
          defaultValue={begin}
          required
          max={end}
        />
      </label>
      <label>
        Through
        <input type="date" name="end" defaultValue={end} required max={end} />
      </label>
      <label>
        {complaints ? "Product" : "First source"}
        <select name={complaints ? "product" : "source"}>
          {options.map((x) => (
            <option key={x} value={x}>
              {pretty(x)}
            </option>
          ))}
        </select>
      </label>
      {!complaints && (
        <label className="mature">
          <input type="checkbox" name="mature" value="true" /> Full 30 days only
        </label>
      )}
      <button>Apply filters</button>
      <button type="reset" className="light">
        Reset
      </button>
    </form>
  );
}
function Traffic({ user }: { user: User }) {
  const [q, query] = useState("");
  const [daily, toggle] = useState(false);
  const { data: d, error } = useData<Dashboard>("marketing/overview?" + q);
  const s = d?.stats;
  const activity = d && (daily ? d.daily : d.monthly);
  return (
    <>
      <Range onChange={query} />
      {error ? (
        <p role="alert">{error}</p>
      ) : !d || !s || !activity ? (
        <p>Counting visitors…</p>
      ) : !s.visitors ? (
        <article>No visitors in this cohort. Try a wider date range.</article>
      ) : (
        <ChartSource.Provider value="DEMO-WEB · Synthetic activity · UTC">
          <div className="version">
            <span>
              {count(s.incomplete)} visitors with less than 30 days of follow-up{" "}
              {q.includes("mature=true") ? "excluded" : "included"}
            </span>
            <a href={"/api/v1/marketing/export?" + q}>Download summary ZIP</a>
          </div>
          <div className="numbers">
            {[
              ["visitors", "Unique visitors"],
              ["sessions", "Sessions"],
              ["overall", "Visit to funded"],
              ["cac", "Est. cost per acquisition"],
            ].map(([k, label]) => (
              <article key={k}>
                <small>{label}</small>
                <b>{fmt(k, s[k])}</b>
              </article>
            ))}
          </div>
          <div className="pair">
            <article>
              <h2>Visitor funnel</h2>
              <div className="step">
                <small>Stage</small>
                <small>Visitors</small>
                <small>From prior</small>
                <small>Lost</small>
              </div>
              {d.stages.map((r) => (
                <div className="step" key={String(r.stage)}>
                  <div>
                    {pretty(String(r.stage))}
                    <div className="track">
                      <i
                        style={{
                          width: (100 * Number(r.visitors)) / s.visitors + "%",
                        }}
                      />
                    </div>
                  </div>
                  <b>{fmt("visitors", r.visitors)}</b>
                  <span>{fmt("conversion", r.conversion)}</span>
                  <span>{fmt("lost", r.lost)}</span>
                </div>
              ))}
              <small>
                {count(s.invalid_order)} visitors with skipped steps.
                Out-of-order events do not advance the funnel.
              </small>
            </article>
            <div className="activity">
              <button className="light" onClick={() => toggle(!daily)}>
                {daily ? "Monthly" : "Daily"}
              </button>
              <Chart
                title={(daily ? "Daily" : "Monthly") + " active visitors"}
                data={[
                  {
                    type: "scatter",
                    mode: "lines+markers",
                    x: Object.keys(activity),
                    y: Object.values(activity),
                    fill: "tozeroy",
                    line: { width: 2 },
                    marker: { size: 4 },
                  },
                ]}
              />
            </div>
          </div>
          <article>
            <h2>Engagement in the selected dates</h2>
            <div className="stats">
              {[
                "new",
                "returning",
                "page_views",
                "registered_in_period",
                "average_seconds",
                "median_seconds",
                "missing_duration",
                "acquired",
              ].map((k) => (
                <div key={k}>
                  <small>{pretty(k)}</small>
                  <b>{fmt(k, s[k])}</b>
                </div>
              ))}
            </div>
            <p>
              Each visitor enters once at their first visit in the selected
              period. We follow them across sessions for up to 30 days, through
              1 Dec 2026. A visitor is active on days with an event.
            </p>
            <details>
              <summary>How we count registrations and costs</summary>
              Registration counts in engagement use the selected dates. The
              funnel includes later conversions inside the follow-up window.
              Acquired visitors are first-time visitors who register for the
              first time in that window. We divide estimated spend of{" "}
              {fmt("spend", s.spend)} by these acquisitions. We spread each
              campaign budget evenly across its days and include only eligible
              entry dates. A dash means no denominator or unavailable data.
            </details>
          </article>
          <div className="pair">
            <Bars title="Visitors by first source" series={d.sources} />
            <Bars title="Sessions by device" series={d.devices} />
          </div>
          <article>
            <h2>Campaigns</h2>
            <p>
              Conversion measures visitors who reached disbursement. Spend and
              CAC are estimated in INR.
            </p>
            <Table rows={d.campaigns} />
          </article>
          <article>
            <h2>Monthly cohorts</h2>
            <p>Incomplete counts visitors with shorter follow-up.</p>
            <Table rows={d.cohorts} />
          </article>
          <Draft
            key={q}
            user={user}
            filters={d.filters}
            version={d.version}
            result={pct(s.overall)}
          />
        </ChartSource.Provider>
      )}
    </>
  );
}
function ComplaintsPanel() {
  const [q, query] = useState("");
  const { data: d, error } = useData<Complaints>("marketing/complaints?" + q);
  const [dimension, choose] = useState<"issue" | "product">("issue");
  const months = Array.from(
    new Set(d?.timeline.map((row) => row.period_month)),
  );
  return (
    <>
      <Range onChange={query} complaints />
      {error ? (
        <p role="alert">{error}</p>
      ) : !d ? (
        <p>Loading sample…</p>
      ) : !d.sample ? (
        <article>No complaints in this selection.</article>
      ) : (
        <ChartSource.Provider value="Synthetic complaints · 2 Dec 2025 to 1 Dec 2026">
          <div className="version">
            <h2>{d.sample} synthetic complaints</h2>
            <a href={"/api/v1/marketing/complaints/export?" + q}>
              Download complaint report
            </a>
          </div>
          <p>
            Filtered by issue date and product. The sample is simulated.
            Complaint frequencies cannot measure customer satisfaction or the
            frequency of problems across all customers.
          </p>
          <div className="pair">
            <Bars title="Top issues" series={d.issue} />
            <Bars title="Responses" series={d.response} />
          </div>
          <label>
            Monthly breakdown{" "}
            <select
              value={dimension}
              onChange={(e) => choose(e.target.value as typeof dimension)}
            >
              <option value="issue">Issue</option>
              <option value="product">Product</option>
            </select>
          </label>
          <Chart
            title={"Complaints by " + dimension}
            data={Object.keys(d[dimension]).map((name) => ({
              name,
              type: "bar",
              x: months,
              y: months.map((m) =>
                d.timeline
                  .filter((r) => r.period_month === m && r[dimension] === name)
                  .reduce((a, r) => a + r.complaints, 0),
              ),
            }))}
            options={{ barmode: "stack" }}
          />
          <article>
            <h2>Approved terms</h2>
            <p>
              Only approved words from simulated text are counted. Score is mean
              binary TF-IDF across selected complaints. No individual narratives
              are shown.
            </p>
            <Table rows={d.terms} />
          </article>
        </ChartSource.Provider>
      )}
    </>
  );
}
export default function Marketing({ user }: { user: User }) {
  const [tab, set] = useState("Acquisition");
  return (
    <div className="workspace marketing">
      <div className="version">
        <h1>Marketing analytics</h1>
        <span className="source">Synthetic web data · 1 Dec 2026</span>
      </div>
      <div className="switches">
        {["Acquisition", "Complaints", "Competitors", "Findings"].map((t) => (
          <button key={t} aria-pressed={tab === t} onClick={() => set(t)}>
            {t}
          </button>
        ))}
      </div>
      {tab === "Acquisition" ? (
        <Traffic user={user} />
      ) : tab === "Complaints" ? (
        <ComplaintsPanel />
      ) : tab === "Competitors" ? (
        <Evidence user={user} />
      ) : (
        <Findings user={user} />
      )}
    </div>
  );
}
