import { useState, type FormEvent } from "react";
import { Chart, ChartSource, useData, count, inr, pretty } from "./Charts";
import "./advanced.css";

type Base = { version: string; as_of: string; reason?: string };
type Group = {
  group: number;
  label: string;
  size: number;
  loans: number;
  funded: number;
  outstanding: number;
  on_time_pct: number;
};
type Segments = Base & {
  customers: number;
  selected: number;
  missing: number;
  groups: Group[];
  comparison: {
    k: number;
    stability: number;
    silhouette: number;
    smallest: number;
    eligible: boolean;
  }[];
};
type Forecast = Base & {
  history: Record<string, number>;
  selected: string;
  comparison: { method: string; mae: number; rmse: number; n: number }[];
  future: {
    month: string;
    estimate: number;
    errors: number;
    low: number | null;
    high: number | null;
  }[];
};
type Flag = {
  id: string;
  reference: string;
  rule: string;
  observed: number;
  expected: string;
  unit: string;
  severity: string;
  status: string;
  reason: string;
  revision: number;
};
type Alerts = Base & {
  flags: Flag[];
  matching: number;
  total: number;
  open: number;
  payments: number;
  fixture: {
    planted: number;
    cases: number;
    recall: number;
    precision: number;
  };
};
type Metric = {
  roc_auc: number;
  average_precision: number;
  f1: number;
  precision: number;
  recall: number;
  brier: number;
  matrix: number[][];
  threshold: number;
  calibration: { observed: number[]; estimated: number[] };
};
type Bank = Base & {
  selected: string;
  features: string[];
  models: Record<string, { test: Metric; validation: Metric }>;
  split: Record<string, { rows: number; positive: number }>;
  average_precision_ci: number[];
};
const names = {
  segments: "Customer segments",
  forecast: "Loan forecast",
  anomalies: "Anomaly review",
  bank: "Bank marketing",
};
type Tab = keyof typeof names;
const models: Record<string, string> = {
  logistic: "Logistic regression",
  dummy: "Majority baseline",
  tree: "Decision tree",
  forest: "Random forest",
};
const pct = (v: number) => (100 * v).toFixed(1) + "%";
function Stats({ values }: { values: Record<string, string | number> }) {
  return (
    <div className="numbers">
      {Object.entries(values).map(([k, v]) => (
        <article key={k}>
          <small>{k}</small>
          <b>{typeof v === "number" ? count(v) : v}</b>
        </article>
      ))}
    </div>
  );
}
function Grid({
  headers,
  rows,
}: {
  headers: string[];
  rows: (number | string)[][];
}) {
  return (
    <div className="table" tabIndex={0}>
      <table>
        <thead>
          <tr>
            {headers.map((h) => (
              <th key={h}>{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              {r.map((v, j) => (
                <td key={j}>{v}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
function Groups({ data: d }: { data: Segments }) {
  const chosen = d.comparison.find((r) => r.k === d.selected)!;
  const labels = d.groups.map((g) => "Group " + g.group);
  return (
    <>
      <Stats
        values={{
          "Funded borrowers": d.customers,
          "Selected groups": d.selected,
          Silhouette: chosen.silhouette.toFixed(3),
          "Seed stability": chosen.stability.toFixed(3),
        }}
      />
      <article>
        <h2>Borrowing patterns</h2>
        <p>
          Each borrower counts once. Groups describe past activity only. They do
          not determine loan eligibility.
        </p>
        <div className="ml-share">
          {d.groups.map((g) => (
            <i key={g.group} style={{ width: pct(g.size / d.customers) }} />
          ))}
        </div>
        {d.groups.map((g) => (
          <div className="ml-group" key={g.group}>
            <b>
              Group {g.group} · {g.label}
            </b>
            <span>
              {g.size} borrowers · {pct(g.size / d.customers)}
            </span>
          </div>
        ))}
        <Grid
          headers={[
            "Group",
            "Avg. loans",
            "Avg. funding",
            "Avg. outstanding",
            "Avg. on time",
          ]}
          rows={d.groups.map((g) => [
            g.group,
            g.loans,
            inr(g.funded),
            inr(g.outstanding),
            g.on_time_pct + "%",
          ])}
        />
        <small>
          Group averages use original units. Missing feature values replaced by
          the portfolio median · {d.missing}
        </small>
      </article>
      <div className="pair">
        <Chart
          title="Average amount per borrower (INR)"
          data={[
            {
              type: "bar",
              name: "Funded",
              x: labels,
              y: d.groups.map((g) => g.funded),
            },
            {
              type: "bar",
              name: "Outstanding",
              x: labels,
              y: d.groups.map((g) => g.outstanding),
            },
          ]}
        />
        <Chart
          title="Group separation and stability"
          data={["silhouette", "stability"].map((k) => ({
            type: "scatter",
            mode: "lines+markers",
            name: pretty(k),
            x: d.comparison.map((r) => r.k),
            y: d.comparison.map((r) => r[k as "silhouette" | "stability"]),
          }))}
          options={{ xaxis: { title: { text: "Number of groups" }, dtick: 1 } }}
        />
      </div>
      <article>
        <h2>How the groups were selected</h2>
        <p>
          K-means uses standardized loan count, funding, on-time share and
          balance. We chose the highest mean silhouette with stability of at
          least 0.75 and at least 10 members in every group across three seeds.
          Names and demographics are excluded.
        </p>
        <Grid
          headers={[
            "Groups",
            "Silhouette",
            "Stability (ARI)",
            "Smallest",
            "Eligible",
          ]}
          rows={d.comparison.map((r) => [
            r.k,
            r.silhouette,
            r.stability,
            r.smallest,
            r.eligible ? "Yes" : "No",
          ])}
        />
      </article>
    </>
  );
}
function Outlook({ data: d }: { data: Forecast }) {
  const months = Object.keys(d.history),
    values = Object.values(d.history);
  const x = d.future.map((r) => r.month);
  const range = d.future.every((r) => r.low != null);
  return (
    <>
      <Stats
        values={{
          "Full months": months.length,
          "Last month": values.at(-1)!,
          "Next month (loans)": d.future[0].estimate,
          Method: d.selected,
        }}
      />
      <Chart
        title="Funded loans per month"
        data={[
          ...(range
            ? [
                {
                  type: "scatter",
                  x,
                  y: d.future.map((r) => r.low),
                  mode: "lines",
                  line: { width: 0 },
                  showlegend: false,
                  hoverinfo: "skip",
                },
                {
                  type: "scatter",
                  x,
                  y: d.future.map((r) => r.high),
                  mode: "lines",
                  line: { width: 0 },
                  fill: "tonexty",
                  fillcolor: "#e4aa493d",
                  name: "Historical error range",
                },
              ]
            : []),
          {
            type: "scatter",
            mode: "lines+markers",
            x: months,
            y: values,
            name: "Observed",
            line: { color: "#087d70" },
          },
          {
            type: "scatter",
            mode: "lines+markers",
            x: [months.at(-1), ...x],
            y: [values.at(-1), ...d.future.map((r) => r.estimate)],
            name: "Forecast",
            line: { dash: "dot", color: "#ac6118" },
          },
        ]}
      />
      <article>
        <h2>Next three months</h2>
        <Grid
          headers={["Month", "Estimated loans", "Low", "High", "Past errors"]}
          rows={d.future.map((r) => [
            r.month,
            r.estimate,
            r.low ?? "—",
            r.high ?? "—",
            r.errors,
          ])}
        />
        <p>
          The range uses the 90th percentile of absolute errors for each horizon
          when at least eight errors exist. It describes past errors and cannot
          guarantee future coverage.
        </p>
      </article>
      <article>
        <h2>Rolling backtest</h2>
        <p>
          Only complete months enter the series. Each forecast uses the history
          available at that point. Lower errors are better. The lowest mean
          absolute error selects the method.
        </p>
        {d.comparison.length ? (
          <Grid
            headers={["Method", "Predictions", "MAE (loans)", "RMSE (loans)"]}
            rows={d.comparison.map((r) => [r.method, r.n, r.mae, r.rmse])}
          />
        ) : (
          <p>
            Only 12 months available. Using the last month without a backtest.
          </p>
        )}
      </article>
    </>
  );
}

function Review({
  data: d,
  csrf,
  reload,
  status,
  filter,
  page,
  move,
}: {
  data: Alerts;
  csrf: string;
  reload: () => void;
  status: string;
  filter: (v: string) => void;
  page: number;
  move: (v: number) => void;
}) {
  const [item, choose] = useState<Flag>();
  const [message, set] = useState("");
  const [busy, wait] = useState(false);
  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!item || busy) return;
    wait(true);
    try {
      const values = Object.fromEntries(new FormData(e.currentTarget));
      const response = await fetch("/api/v1/anomalies/" + item.id + "/review", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
        body: JSON.stringify({ ...values, revision: item.revision }),
      });
      if (!response.ok) throw Error((await response.json()).detail);
      choose(undefined);
      reload();
    } catch (e) {
      set((e as Error).message);
    } finally {
      wait(false);
    }
  }
  return (
    <>
      <Stats
        values={{
          "Successful receipts": d.payments,
          "Rule alerts": d.total,
          "Awaiting review": d.open,
          "Reviewed or cleared": d.total - d.open,
        }}
      />
      <article>
        <div className="version">
          <h2>Check unusual activity</h2>
          <label>
            Review status{" "}
            <select value={status} onChange={(e) => filter(e.target.value)}>
              {["All", "Open", "Reviewed", "False positive"].map((k) => (
                <option key={k}>{k}</option>
              ))}
            </select>
          </label>
        </div>
        <p>
          One event may trigger multiple rules. Flags ask for a review and do
          not establish fraud. Payments remain unchanged.
        </p>
        {item && (
          <form key={item.id} className="ml-review" onSubmit={save}>
            <h2>
              Review {item.reference} · {item.rule}
            </h2>
            <label>
              Decision{" "}
              <select
                name="status"
                defaultValue={item.status === "Open" ? "Reviewed" : item.status}
              >
                <option>Reviewed</option>
                <option>False positive</option>
              </select>
            </label>
            <label>
              Review reason
              <input
                required
                minLength={3}
                maxLength={350}
                name="reason"
                defaultValue={item.reason}
              />
            </label>
            <div className="actions">
              <button disabled={busy}>Save review</button>
              <button
                disabled={busy}
                type="button"
                className="light"
                onClick={() => choose(undefined)}
              >
                Cancel
              </button>
            </div>
            {message && <p role="alert">{message}</p>}
          </form>
        )}
        {d.flags.map((r) => (
          <div className="ml-alert" key={r.id}>
            <div>
              <b>
                {r.reference} · {r.rule}
              </b>
              <div>
                {r.status} · {r.severity}
              </div>
            </div>
            <div>
              <b>
                {r.unit === "INR" ? inr(r.observed, 2) : r.observed + " loans"}
              </b>
              <div>Expected · {r.expected}</div>
            </div>
            <button
              className="light"
              onClick={() => {
                choose(r);
                set("");
                requestAnimationFrame(() =>
                  document
                    .querySelector(".ml-review")
                    ?.scrollIntoView({ block: "center" }),
                );
              }}
            >
              Review {r.reference}
            </button>
          </div>
        ))}
        {!d.matching && <p>No matching alerts.</p>}
        <div className="version">
          <button
            className="light"
            disabled={page <= 1}
            onClick={() => move(page - 1)}
          >
            Previous
          </button>
          <span>
            Page {page} · {count(d.matching)} alerts
          </span>
          <button
            className="light"
            disabled={page * 10 >= d.matching}
            onClick={() => move(page + 1)}
          >
            Next
          </button>
        </div>
      </article>
      <article>
        <h2>Detection rules</h2>
        <p>
          We check duplicate receipts, installment limits, the 1.5 × IQR rule,
          absolute Z-scores over 3 and monthly funding changes over 50% after at
          least 10 loans.
        </p>
        <p>
          Separate synthetic test · {d.fixture.planted} planted events in{" "}
          {d.fixture.cases} cases. Precision {pct(d.fixture.precision)} · Recall{" "}
          {pct(d.fixture.recall)}. This small test cannot measure real fraud
          detection.
        </p>
      </article>
    </>
  );
}

function Study({ data: d }: { data: Bank }) {
  const m = d.models[d.selected].test;
  const splits = ["train", "validation", "test"];
  const rates = splits.map((k) => d.split[k].positive / d.split[k].rows);
  return (
    <>
      <Stats
        values={{
          "Public records": Object.values(d.split).reduce(
            (s, g) => s + g.rows,
            0,
          ),
          "Selected model": models[d.selected],
          "Test ROC AUC": m.roc_auc.toFixed(3),
          "Average precision": m.average_precision.toFixed(3),
        }}
      />
      <article>
        <h2>Will a campaign call lead to a term deposit?</h2>
        <p>
          This historical study uses records from a Portuguese bank. A
          chronological split keeps later campaign outcomes out of training. The
          subscription rate changed from {pct(rates[0])} in training to{" "}
          {pct(rates[2])} in testing. The model underestimated subscription
          rates. Do not use it to select or contact people.
        </p>
        <Grid
          headers={["Period", "Records", "Subscriptions", "Rate"]}
          rows={splits.map((k, i) => [
            pretty(k),
            count(d.split[k].rows),
            count(d.split[k].positive),
            pct(rates[i]),
          ])}
        />
        <small>
          UCI Bank Marketing · DOI 10.24432/C5K306 · Public study kept separate
          from demo loan data
        </small>
      </article>
      <article>
        <h2>Held-out results</h2>
        <p>
          Validation average precision selected the model. Each model’s
          threshold was set on validation data before the test.
        </p>
        <Grid
          headers={[
            "Model",
            "Validation AP",
            "Test AP",
            "ROC AUC",
            "Precision",
            "Recall",
            "F1",
            "Brier",
          ]}
          rows={Object.entries(d.models).map(([k, v]) => [
            models[k],
            v.validation.average_precision.toFixed(3),
            ...[
              v.test.average_precision,
              v.test.roc_auc,
              v.test.precision,
              v.test.recall,
              v.test.f1,
              v.test.brier,
            ].map((x) => x.toFixed(3)),
          ])}
        />
        <p>
          Pre-call fields · {d.features.join(", ")}. Call duration and current
          campaign activity were excluded.
        </p>
      </article>
      <div className="pair">
        <Chart
          title="Estimated vs observed subscription rate"
          data={[
            {
              type: "scatter",
              x: [0, 1],
              y: [0, 1],
              name: "Ideal",
              line: { dash: "dot", color: "#91a2ad" },
            },
            {
              type: "scatter",
              mode: "lines+markers",
              name: "Test groups",
              x: m.calibration.estimated,
              y: m.calibration.observed,
            },
          ]}
          options={{
            xaxis: { tickformat: ".0%" },
            yaxis: { tickformat: ".0%" },
          }}
        />
        <article>
          <h2>Test decisions at {pct(m.threshold)}</h2>
          <Grid
            headers={["Actual", "Predicted no", "Predicted yes"]}
            rows={m.matrix.map((row, i) => [
              i ? "Subscribed" : "No deposit",
              ...row.map((n) => count(n)),
            ])}
          />
          <p>
            The model flagged {count(m.matrix[0][1])} non-subscribers
            incorrectly. High recall comes with many false positives.
          </p>
          <small>
            Average precision · 95% bootstrap interval{" "}
            {d.average_precision_ci.map((n) => n.toFixed(3)).join(" – ")}
          </small>
        </article>
      </div>
    </>
  );
}

export default function Advanced({ csrf }: { csrf: string }) {
  const [tab, select] = useState<Tab>("segments");
  const [page, move] = useState(1);
  const [status, set] = useState("All");
  const [tick, update] = useState(0);
  const [notice, say] = useState("");
  const { data: d, error } = useData<Segments | Forecast | Alerts | Bank>(
    "advanced/" +
      tab +
      "?page=" +
      page +
      "&status=" +
      encodeURIComponent(status) +
      "&refresh=" +
      tick,
  );
  const source =
    tab === "bank"
      ? "UCI Bank Marketing · Historical research"
      : "DEMO-FIN · Synthetic · " + (d?.as_of || "");
  return (
    <div className="advanced">
      <div className="version">
        <h1>Advanced analytics</h1>
        {d && <span className="source">{source}</span>}
      </div>
      <div className="actions ml-tabs">
        {(Object.keys(names) as Tab[]).map((k) => (
          <button
            key={k}
            className={tab === k ? "" : "light"}
            aria-pressed={tab === k}
            onClick={() => {
              select(k);
              move(1);
              set("All");
              say("");
            }}
          >
            {names[k]}
          </button>
        ))}
      </div>
      {error ? (
        <p role="alert">{error}</p>
      ) : !d ? (
        <p role="status">Loading analysis…</p>
      ) : (
        <ChartSource.Provider value={source}>
          <div className="version">
            <span>Version {d.version.slice(0, 10)}</span>
            <a
              href={"/api/v1/advanced/" + tab + "/export?version=" + d.version}
            >
              {tab === "anomalies"
                ? "Export all alerts"
                : "Download results ZIP"}
            </a>
          </div>
          {notice && <p role="status">{notice}</p>}
          {d.reason ? (
            <article>{d.reason}</article>
          ) : tab === "segments" ? (
            <Groups data={d as Segments} />
          ) : tab === "forecast" ? (
            <Outlook data={d as Forecast} />
          ) : tab === "bank" ? (
            <Study data={d as Bank} />
          ) : (
            <Review
              key={status + page}
              data={d as Alerts}
              csrf={csrf}
              page={page}
              move={move}
              status={status}
              filter={(v) => {
                set(v);
                move(1);
              }}
              reload={() => {
                say("Review saved. Original payment data preserved.");
                move(1);
                update(tick + 1);
              }}
            />
          )}
        </ChartSource.Provider>
      )}
    </div>
  );
}
