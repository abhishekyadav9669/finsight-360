import { useState } from "react";
import { count, inr, useData } from "./Charts";

const dimensions = {
  month: "Month",
  category: "Product category",
  lender: "Lender",
  region: "Region",
  source: "Application source",
  tenure: "Contract tenure",
  rate: "Annual interest rate",
};

type BreakdownRow = {
  group: string;
  applications: number;
  approved: number;
  decided: number;
  approval_rate_pct: number | null;
  funded_applications: number;
  application_conversion_pct: number | null;
  requested_INR: string;
  approved_requested_INR: string;
  issued_loans: number;
  disbursed_INR: string;
};

function ratio(value: number | null, numerator: number, denominator: number) {
  return value === null
    ? "N/A"
    : `${count(value)}% (${count(numerator)} / ${count(denominator)})`;
}

export default function LoanBreakdown({
  query,
  snapshot,
}: {
  query: string;
  snapshot: string;
}) {
  const [dimension, select] = useState<keyof typeof dimensions>("month");
  const params = new URLSearchParams(query);
  params.set("dimension", dimension);
  params.set("snapshot", snapshot);
  const suffix = "?" + params.toString();
  const { data, error, retry } = useData<{
    rows: BreakdownRow[];
    hidden: boolean;
  }>("analytics/loan-breakdown" + suffix);

  return (
    <article>
      <div className="version">
        <h2>Loan breakdown</h2>
        {data && data.rows.length > 0 && (
          <div className="actions">
            {(["csv", "xlsx"] as const).map((kind) => (
              <a
                key={kind}
                href={
                  "/api/v1/analytics/loan-breakdown/export/" + kind + suffix
                }
              >
                Download loan breakdown {kind.toUpperCase()}
              </a>
            ))}
          </div>
        )}
      </div>
      <label>
        Group loans by
        <select
          value={dimension}
          onChange={(event) =>
            select(event.target.value as keyof typeof dimensions)
          }
        >
          {Object.entries(dimensions).map(([key, name]) => (
            <option key={key} value={key}>
              {name}
            </option>
          ))}
        </select>
      </label>
      <p>
        Applications are grouped by submission date. Approval and conversion use
        outcomes known by the selected cutoff. Loans issued and disbursed
        amounts use the issue date.
        {(dimension === "tenure" || dimension === "rate") &&
          " These groups use the signed loan terms. Applications without an issued loan at the cutoff appear in a separate row."}
      </p>
      {error ? (
        <p role="alert">
          {error}{" "}
          <button className="light" onClick={retry}>
            Try again
          </button>
        </p>
      ) : !data ? (
        <p role="status">Loading loan breakdown.</p>
      ) : (
        <>
          {data.hidden && (
            <p>Some groups are hidden to protect small cohorts.</p>
          )}
          {data.rows.length === 0 ? (
            <p>No eligible groups for these filters.</p>
          ) : (
            <div
              className="table"
              tabIndex={0}
              role="region"
              aria-label="Loan breakdown"
            >
              <table>
                <thead>
                  <tr>
                    {[
                      dimensions[dimension],
                      "Applications",
                      "Requested",
                      "Requested on approved applications",
                      "Approval rate",
                      "Application conversion",
                      "Loans issued",
                      "Disbursed",
                    ].map((label) => (
                      <th key={label} scope="col">
                        {label}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {data.rows.map((row) => (
                    <tr key={row.group}>
                      <th scope="row">{row.group}</th>
                      <td>{count(row.applications)}</td>
                      <td>{inr(row.requested_INR, 2)}</td>
                      <td>{inr(row.approved_requested_INR, 2)}</td>
                      <td>
                        {ratio(
                          row.approval_rate_pct,
                          row.approved,
                          row.decided,
                        )}
                      </td>
                      <td>
                        {ratio(
                          row.application_conversion_pct,
                          row.funded_applications,
                          row.applications,
                        )}
                      </td>
                      <td>{count(row.issued_loans)}</td>
                      <td>{inr(row.disbursed_INR, 2)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </article>
  );
}
