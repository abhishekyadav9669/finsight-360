import { useState } from "react";
import { Chart, ChartSource, count, inr, pretty, useData } from "./Charts";

type Stats = {
  borrowers: number;
  loans: number;
  repeat: number | null;
  amount: string;
  average: string | null;
  due: number | null;
  on_time: number | null;
  rate: number | null;
};
type Row = Stats & { name: string; share: number | null };
type Slice<T> = { hidden: boolean; rows: T[] };
type Analysis = {
  hidden: boolean;
  overall: Stats;
  segments: Record<string, Slice<Row>>;
  lenders: Row[];
  hhi: number | null;
  masked: boolean;
  trend: Slice<Row>;
  matrix: Slice<{ name: string; amounts: Record<string, string> }>;
};
const dimensions = {
  income_band: "Monthly income (INR)",
  debt_band: "Debt to income",
  category: "Loan category",
};
const number = (value: number | null) =>
  value === null ? "Hidden" : count(value);
const percent = (value: number | null) =>
  value === null ? "—" : count(value) + "%";
function Privacy() {
  return (
    <p className="cohort-note">
      Some values are hidden to protect groups with fewer than 10 borrowers.
      Related values may also be hidden to prevent subtraction.
    </p>
  );
}
function Cards({
  s,
  hhi,
  customers,
}: {
  s: Stats;
  hhi: number | null;
  customers: boolean;
}) {
  const items = customers
    ? [
        ["Distinct borrowers", count(s.borrowers)],
        ["Repeat borrowers", number(s.repeat)],
        ["Funded loans", count(s.loans)],
        ["On-time rate", percent(s.rate)],
      ]
    : [
        ["Funded principal", inr(s.amount)],
        ["Funded loans", count(s.loans)],
        ["Average principal", inr(s.average!, 2)],
        ["Concentration (HHI)", hhi?.toFixed(4) ?? "—"],
      ];
  return (
    <div className="numbers">
      {items.map(([label, v]) => (
        <article key={label}>
          <small>{label}</small>
          <b>{v}</b>
        </article>
      ))}
    </div>
  );
}
function Rates({ stats: s }: { stats: Stats }) {
  return (
    <>
      <td>{s.due === null ? "—" : number(s.on_time) + " / " + count(s.due)}</td>
      <td>{percent(s.rate)}</td>
    </>
  );
}
function Borrowers({
  data,
  pick,
}: {
  data: Analysis;
  pick: (key: string) => void;
}) {
  const [dimension, set] = useState("income_band");
  const section = data.segments[dimension];
  const rows = [...section.rows].sort(
    (a, b) => b.borrowers - a.borrowers || a.name.localeCompare(b.name),
  );
  return (
    <>
      <article>
        <div className="version">
          <h2>Borrower groups</h2>
          <label>
            Group by{" "}
            <select value={dimension} onChange={(e) => set(e.target.value)}>
              {Object.entries(dimensions).map(([k, v]) => (
                <option key={k} value={k}>
                  {v}
                </option>
              ))}
            </select>
          </label>
        </div>
        <p>
          Each borrower received a loan in this period. Repeat borrowers have
          more than one funded loan across the full portfolio by the end date.
        </p>
        {dimension === "debt_band" && (
          <p>
            Debt to income is existing monthly debt divided by monthly income.
            Missing or nonpositive income is shown as Unknown.
          </p>
        )}
        {dimension === "category" && (
          <p>
            Choose a category to filter the portfolio. A borrower may appear in
            multiple categories.
          </p>
        )}
        {(section.hidden ||
          data.overall.repeat === null ||
          rows.some((x) => x.repeat === null)) && <Privacy />}
        {rows.length > 0 && (
          <div
            className="table"
            role="region"
            aria-label="Borrower comparison"
            tabIndex={0}
          >
            <table>
              <thead>
                <tr>
                  <th>Group</th>
                  <th>Borrowers</th>
                  <th>Repeat</th>
                  <th>Loans</th>
                  <th>Funded (INR)</th>
                  <th>On time / due</th>
                  <th>On-time rate</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((x) => (
                  <tr key={x.name}>
                    <th scope="row">
                      {dimension === "category" ? (
                        <button className="light" onClick={() => pick(x.name)}>
                          {pretty(x.name)}
                        </button>
                      ) : (
                        x.name
                      )}
                    </th>
                    <td>{count(x.borrowers)}</td>
                    <td>{number(x.repeat)}</td>
                    <td>{count(x.loans)}</td>
                    <td>{inr(x.amount)}</td>
                    <Rates stats={x} />
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </article>
      {rows.length > 0 && (
        <Chart
          title="Distinct borrowers by group"
          data={[
            {
              type: "bar",
              orientation: "h",
              x: rows.map((x) => x.borrowers),
              y: rows.map((x) => pretty(x.name)),
            },
          ]}
          options={{ yaxis: { automargin: true, autorange: "reversed" } }}
        />
      )}
    </>
  );
}
function Lenders({
  data: d,
  pick,
}: {
  data: Analysis;
  pick: (name: string) => void;
}) {
  const trend = d.trend.rows;
  return (
    <>
      <article>
        <h2>Funding by lender</h2>
        <p>
          Ordered by principal issued in this period. Select a lender to see its
          monthly trend. Shares use all eligible funding in the current filters,
          including unknown lenders.
        </p>
        {d.masked && <Privacy />}
        {d.lenders.length > 0 && (
          <div
            className="table"
            role="region"
            aria-label="Lender comparison"
            tabIndex={0}
          >
            <table>
              <thead>
                <tr>
                  <th>Lender</th>
                  <th>Loans</th>
                  <th>Borrowers</th>
                  <th>Funded (INR)</th>
                  <th>Share</th>
                  <th>Average (INR)</th>
                  <th>On time / due</th>
                  <th>On-time rate</th>
                </tr>
              </thead>
              <tbody>
                {d.lenders.map((x) => (
                  <tr key={x.name}>
                    <th scope="row">
                      <button className="light" onClick={() => pick(x.name)}>
                        {x.name}
                      </button>
                    </th>
                    <td>{count(x.loans)}</td>
                    <td>{count(x.borrowers)}</td>
                    <td>{inr(x.amount)}</td>
                    <td>{percent(x.share)}</td>
                    <td>{inr(x.average!, 2)}</td>
                    <Rates stats={x} />
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p>
          HHI adds the squared funding shares as fractions. A value of 1 means a
          single lender funded the selection. Funding volume does not measure
          profit.
        </p>
      </article>
      {trend.length > 0 && (
        <Chart
          title="Principal by issue month (INR)"
          data={[
            {
              type: "bar",
              x: trend.map((x) => x.name),
              y: trend.map((x) => +x.amount),
            },
          ]}
          options={{ xaxis: { type: "category", automargin: true } }}
        />
      )}
      <article>
        <h2>Monthly loan cohorts</h2>
        {d.trend.hidden && <Privacy />}
        {trend.length > 0 && (
          <div
            className="table"
            role="region"
            aria-label="Monthly funding"
            tabIndex={0}
          >
            <table>
              <thead>
                <tr>
                  <th>Issued</th>
                  <th>Loans</th>
                  <th>Funded (INR)</th>
                  <th>On time / due</th>
                  <th>On-time rate</th>
                </tr>
              </thead>
              <tbody>
                {trend.map((x) => (
                  <tr key={x.name}>
                    <th scope="row">{x.name}</th>
                    <td>{count(x.loans)}</td>
                    <td>{inr(x.amount)}</td>
                    <Rates stats={x} />
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </article>
      <article>
        <h2>Funding by lender and category (INR)</h2>
        {d.matrix.hidden ? (
          <Privacy />
        ) : (
          <div
            className="table"
            role="region"
            aria-label="Category matrix"
            tabIndex={0}
          >
            <table>
              <thead>
                <tr>
                  <th>Lender</th>
                  {d.matrix.rows.map((c) => (
                    <th key={c.name}>{pretty(c.name)}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {d.lenders.map((x) => (
                  <tr key={x.name}>
                    <th scope="row">{x.name}</th>
                    {d.matrix.rows.map((c) => (
                      <td key={c.name}>{inr(c.amounts[x.name] ?? 0)}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </article>
    </>
  );
}
export default function Cohorts({
  view,
  query,
  snapshot,
  start,
  end,
  pick,
}: {
  view: string;
  query: string;
  snapshot: string;
  start: string;
  end: string;
  pick: (key: string) => void;
}) {
  const customers = view === "Borrowers";
  const [retry, bump] = useState(0);
  const params = new URLSearchParams(query);
  params.set("snapshot", snapshot);
  if (retry) params.set("_retry", String(retry));
  const { data: d, error } = useData<Analysis>(
    "analytics/" + (customers ? "customers" : "lenders") + "?" + params,
  );
  if (error)
    return (
      <article role="alert">
        {error} <button onClick={() => bump(retry + 1)}>Try again</button>
      </article>
    );
  if (!d) return <p role="status">Calculating funding and repayments…</p>;
  if (d.hidden)
    return (
      <article>
        <Privacy />
        <p>Choose a wider period or reset the filters.</p>
      </article>
    );
  if (!d.overall.loans)
    return (
      <article>
        No funded loans in this selection. Widen the dates or reset the filters.
      </article>
    );
  return (
    <ChartSource.Provider value={"Synthetic loans | " + start + " to " + end}>
      <Cards customers={customers} s={d.overall} hhi={d.hhi} />
      {customers &&
        Object.values(d.segments).some((group) => group.rows.length > 0) && (
          <p>
            <a href={"/api/v1/analytics/customers/segments.csv?" + params}>
              Download borrower segments CSV
            </a>
          </p>
        )}
      <p>
        Loans issued from {start} through {end}. On-time rates count
        installments paid in full by their due date, among those due by {end}. A
        dash indicates insufficient data. Rates require 10 borrowers with
        payments due.
      </p>
      {customers ? (
        <Borrowers data={d} pick={pick} />
      ) : (
        <Lenders data={d} pick={pick} />
      )}
    </ChartSource.Provider>
  );
}
