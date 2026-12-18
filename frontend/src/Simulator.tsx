import { useState, useEffect } from "react";
import { Chart, inr } from "./Charts";
type Row = {
  month: number;
  due: string;
  opening: string;
  principal: string;
  interest: string;
  payment: string;
  closing: string;
};
type Result = {
  emi: string;
  total_repayment: string;
  total_interest: string;
  months: number;
  principal: string;
  annual_rate_pct: string;
  dti_pct: string | null;
  emi_income_pct: string | null;
  schedule: Row[];
};
const start = {
  principal: "100000",
  annual_rate_pct: "12",
  months: "12",
  start_date: "2026-12-01",
  monthly_income: "35000",
  existing_monthly_debt: "3000",
};
const fields = {
  principal: "Loan amount (₹)",
  annual_rate_pct: "Annual rate (%)",
  months: "Term in months",
  start_date: "Start date",
  monthly_income: "Monthly income (₹)",
  existing_monthly_debt: "Existing monthly debt (₹)",
};
export default function Simulator({ csrf }: { csrf: string }) {
  const [terms, set] = useState(start),
    [r, result] = useState<Result>(),
    [saved, save] = useState<Result[]>([]);
  const [error, warn] = useState(""),
    [limit, change] = useState("40"),
    [page, move] = useState(0);
  async function post(ext = "", signal?: AbortSignal) {
    const response = await fetch("/api/v1/tools/emi" + ext, {
      method: "POST",
      signal,
      headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
      body: JSON.stringify({
        ...terms,
        months: Number(terms.months),
        monthly_income: terms.monthly_income || null,
        existing_monthly_debt: terms.existing_monthly_debt || "0",
      }),
    });
    if (!response.ok)
      throw Error(
        response.status === 401
          ? "Sign in again."
          : "Check the amount, date, rate (0–60%) and term (1–360 whole months).",
      );
    return response;
  }
  useEffect(() => {
    const c = new AbortController();
    result(undefined);
    warn("");
    move(0);
    const t = setTimeout(
      () =>
        post("", c.signal)
          .then((res) => res.json())
          .then((b) => {
            if (!c.signal.aborted) result(b.data);
          })
          .catch((e) => {
            if (!c.signal.aborted) warn(e.message);
          }),
      250,
    );
    return () => {
      clearTimeout(t);
      c.abort();
    };
  }, [terms, csrf]);
  async function download(ext: string) {
    try {
      const blob = await (await post("/" + ext)).blob();
      const link = document.createElement("a");
      link.href = URL.createObjectURL(blob);
      link.download = "EMI_INR." + ext;
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 3000);
    } catch (e) {
      warn((e as Error).message);
    }
  }
  return (
    <>
      <h1>EMI simulator</h1>
      <p>
        Fixed rate · Reducing balance · Educational estimate only. Fees and
        taxes excluded. This is neither a quote nor financial advice.
      </p>
      <article>
        <div className="terms">
          {(Object.keys(start) as (keyof typeof start)[]).map((k) => (
            <label key={k}>
              {fields[k]}
              <input
                type={k === "start_date" ? "date" : "number"}
                min="0"
                step={k === "months" ? 1 : "any"}
                value={terms[k]}
                onChange={(e) => set({ ...terms, [k]: e.target.value })}
              />
            </label>
          ))}
        </div>
        <button className="light" onClick={() => set(start)}>
          Reset inputs
        </button>
      </article>
      {error && <p role="alert">{error}</p>}
      {r && (
        <>
          <div className="cards">
            {[
              ["Monthly EMI", r.emi],
              ["Total interest", r.total_interest],
              ["Total repayment", r.total_repayment],
            ].map(([k, v]) => (
              <article key={k}>
                <small>{k}</small>
                <h2>{inr(v, 2)}</h2>
              </article>
            ))}
          </div>
          <div className="pair">
            <Chart
              title="Closing balance by month (₹)"
              data={[
                {
                  x: [0, ...r.schedule.map((x) => x.month)],
                  y: [+r.principal, ...r.schedule.map((x) => +x.closing)],
                  type: "scatter",
                  mode: "lines",
                  fill: "tozeroy",
                },
              ]}
            />
            <article>
              <h2>Monthly debt load</h2>
              <p>
                {r.dti_pct === null
                  ? "Enter positive income to calculate ratios."
                  : "EMI / income " +
                    r.emi_income_pct +
                    "% · Debt / income " +
                    r.dti_pct +
                    "%"}
              </p>
              <label>
                Reference (%)
                <input
                  type="number"
                  min="0"
                  max="100"
                  value={limit}
                  onChange={(e) => change(e.target.value)}
                />
              </label>
              {limit && +limit >= 0 && +limit <= 100 && r.dti_pct !== null && (
                <p>
                  {+r.dti_pct > +limit ? "Above" : "Within"} your illustrative
                  reference. No eligibility decision.
                </p>
              )}
              <div className="split">
                <i
                  style={{
                    width:
                      (100 * Number(r.principal)) / Number(r.total_repayment) +
                      "%",
                  }}
                />
              </div>
              <p>Principal in teal · Interest in gold</p>
            </article>
          </div>
          <article>
            <div className="version">
              <h2>Compare up to three scenarios</h2>
              <button
                disabled={saved.length >= 3}
                onClick={() => save([...saved, r])}
              >
                Add current
              </button>
            </div>
            <div className="terms">
              {saved.map((x, i) => (
                <p key={i}>
                  {inr(x.principal, 2)} at {x.annual_rate_pct}% · {x.months}{" "}
                  months · EMI {inr(x.emi, 2)} · Interest{" "}
                  {inr(x.total_interest, 2)}{" "}
                  <button
                    className="light"
                    onClick={() => save(saved.filter((_, j) => i !== j))}
                  >
                    Remove
                  </button>
                </p>
              ))}
            </div>
          </article>
          <article>
            <div className="version">
              <h2>Repayment schedule</h2>
              <div className="actions">
                {["csv", "xlsx"].map((x) => (
                  <button key={x} className="light" onClick={() => download(x)}>
                    {x.toUpperCase()} ↓
                  </button>
                ))}
              </div>
            </div>
            <div className="table">
              <table>
                <thead>
                  <tr>
                    {[
                      "Due date",
                      "Opening",
                      "Principal",
                      "Interest",
                      "Payment",
                      "Closing",
                    ].map((k) => (
                      <th key={k}>{k}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {r.schedule.slice(page * 12, page * 12 + 12).map((x) => (
                    <tr key={x.month}>
                      <td>{x.due}</td>
                      {[
                        x.opening,
                        x.principal,
                        x.interest,
                        x.payment,
                        x.closing,
                      ].map((v, i) => (
                        <td key={i}>{inr(v, 2)}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {r.months > 12 && (
              <div className="actions">
                <button disabled={!page} onClick={() => move(page - 1)}>
                  Previous
                </button>
                {page + 1} / {Math.ceil(r.months / 12)}
                <button
                  disabled={(page + 1) * 12 >= r.months}
                  onClick={() => move(page + 1)}
                >
                  Next
                </button>
              </div>
            )}
          </article>
        </>
      )}
    </>
  );
}
