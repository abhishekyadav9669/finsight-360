import { useState, type FormEvent } from "react";
import { pretty, useData } from "./Charts";
export type User = { csrf: string; role: string; permissions: string[] };
type Observation = {
  _id: string;
  revision: number;
  company: string;
  product: string;
  country: string;
  metric: string;
  unit: string;
  basis: string;
  source: string;
  accessed: string;
  effective: string;
  notes: string;
  evidence: string;
  fictional: boolean;
  value: string | null;
  retired: boolean;
  stale: boolean;
  history: Observation[];
};
type Finding = {
  _id: string;
  metric: string;
  version: string;
  result: number;
  filters: { start: string; end: string; source: string; mature: boolean };
  chart: { stage: string; visitors: number }[];
  approved: boolean;
  as_of: string;
  at: string;
  observed: string;
  limitation: string;
  hypothesis: string;
  recommendation: string;
  verification: string;
};
const fields = [
  "observed",
  "limitation",
  "hypothesis",
  "recommendation",
  "verification",
] as const;
async function write(user: User, path: string, method: string, body?: object) {
  const response = await fetch("/api/v1/marketing/" + path, {
    method,
    headers: { "Content-Type": "application/json", "X-CSRF-Token": user.csrf },
    body: JSON.stringify(body),
  });
  if (!response.ok) throw Error((await response.json()).detail);
}
export function Draft({
  user,
  filters,
  version,
  result,
}: {
  user: User;
  filters: object;
  version: string;
  result: string;
}) {
  const [message, set] = useState("");
  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    set("Saving…");
    try {
      await write(user, "findings", "POST", {
        ...Object.fromEntries(new FormData(form)),
        filters,
        version,
      });
      form.reset();
      set("Saved for review. Open Findings to see this snapshot.");
    } catch (err) {
      set((err as Error).message);
    }
  }
  return (
    <article>
      <details>
        <summary>Record a finding · Visit to funded {result}</summary>
        <form onSubmit={save}>
          <p>
            The current filters, metric and funnel will be saved for a separate
            administrator to review.
          </p>
          <div className="editor">
            {fields.map((k) => (
              <label key={k}>
                {pretty(k)}
                <textarea rows={3} name={k} maxLength={600} required />
              </label>
            ))}
          </div>
          <button disabled={message === "Saving…"}>Submit for review</button>
          <p role="status">{message}</p>
        </form>
      </details>
    </article>
  );
}
export function Findings({ user }: { user: User }) {
  const [tick, refresh] = useState(0);
  const [msg, set] = useState("");
  const { data, error } = useData<Finding[]>("marketing/findings?view=" + tick);
  return (
    <div className="workspace marketing">
      <h2>
        {user.role === "manager" ? "Approved findings" : "Research findings"}
      </h2>
      {(msg || error) && <p role="alert">{msg || error}</p>}
      {data?.length === 0 && <p>No findings to display.</p>}
      {data?.map((row) => (
        <article key={row._id}>
          <div className="version">
            <h2>Visit to funded · {row.result}%</h2>
            <span className="source">
              {row.approved ? "Approved" : "Pending review"}
            </span>
          </div>
          <p>
            {row.filters.start} to {row.filters.end} ·{" "}
            {pretty(row.filters.source)} sources ·{" "}
            {row.filters.mature ? "Full follow-up" : "Includes partial cohorts"}
          </p>
          {fields.map((k) => (
            <p key={k}>
              <b>{pretty(k)}</b> {row[k]}
            </p>
          ))}
          <details>
            <summary>Saved funnel and source</summary>
            {row.chart.map((r) => (
              <div key={r.stage}>
                {pretty(r.stage)} · {r.visitors}
                <div className="track">
                  <i
                    style={{
                      width: (100 * r.visitors) / row.chart[0].visitors + "%",
                    }}
                  />
                </div>
              </div>
            ))}
            <small>
              {row.metric} · Synthetic through {row.as_of} · Snapshot{" "}
              {row.version}
            </small>
          </details>
          {user.permissions.includes("manage") && !row.approved && (
            <button
              onClick={async () => {
                try {
                  await write(user, "findings/" + row._id + "/approve", "POST");
                  set("");
                  refresh(tick + 1);
                } catch (e) {
                  set((e as Error).message);
                }
              }}
            >
              Approve for managers
            </button>
          )}
        </article>
      ))}
    </div>
  );
}
function Citation({ item: r }: { item: Observation }) {
  return (
    <div className="entry">
      <b>
        {r.company} · {r.product} ({r.country})
      </b>
      <p>
        {r.fictional ? "Fictional · " : ""}
        {r.metric} · {r.value || "Unknown"} · {r.unit} · {r.basis}
      </p>
      {r.fictional ? (
        <span>{r.source}</span>
      ) : (
        <a href={r.source} rel="noreferrer" target="_blank">
          Source
        </a>
      )}{" "}
      · Accessed {r.accessed} · Effective {r.effective}
      <p>{r.evidence}</p>
      <small>{r.notes}</small>
    </div>
  );
}
const units: Record<string, string[]> = {
  Interest: ["Annual APR", "Annual nominal", "Monthly nominal"],
  Fee: ["INR"],
  Tenure: ["Months", "Years"],
  Onboarding: ["Text"],
  Category: ["Text"],
};
export function Evidence({ user }: { user: User }) {
  const [tick, refresh] = useState(0);
  const { data, error } = useData<{ days: number; items: Observation[] }>(
    "marketing/evidence?view=" + tick,
  );
  const [edit, choose] = useState<Observation>();
  const [metric, change] = useState("Interest");
  const [message, set] = useState("");
  const [compare, select] = useState<string[]>([]);
  const can = user.permissions.some((p) => ["marketing", "manage"].includes(p));
  const items = data?.items || [];
  const [a, b] = items.filter((r) => compare.includes(r._id) && !r.retired);
  const alike =
    a &&
    b &&
    a.basis !== "Unknown" &&
    ["country", "product", "unit", "metric", "basis", "fictional"].every(
      (k) => a[k as keyof Observation] === b[k as keyof Observation],
    );
  function reset(item?: Observation) {
    choose(item);
    change(item?.metric || "Interest");
    set("");
    select([]);
  }
  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const values = Object.fromEntries(new FormData(e.currentTarget));
    set("Saving…");
    try {
      await write(
        user,
        edit ? "evidence/" + edit._id + "/" + edit.revision : "evidence",
        edit ? "PUT" : "POST",
        {
          ...values,
          fictional: !!values.fictional,
          value: values.value || null,
        },
      );
      reset();
      refresh(tick + 1);
      set("Evidence saved.");
    } catch (e) {
      set((e as Error).message);
    }
  }
  return (
    <>
      <article>
        <div className="version">
          <h2>Source register</h2>
          <a href="/api/v1/marketing/evidence/export">Export sources</a>
        </div>
        <p>
          Use public, advertised terms only. Select two entries with matching
          terms. Eligibility, dates and other fees may differ. This educational
          comparison gives no borrowing advice.
        </p>
        {can && (
          <form
            key={(edit?._id || "new") + tick}
            onSubmit={save}
            id="observation"
          >
            <div className="editor">
              {(["company", "product", "country"] as const).map((k) => (
                <label key={k}>
                  {pretty(k)}
                  <input
                    required
                    name={k}
                    maxLength={150}
                    defaultValue={edit?.[k]}
                  />
                </label>
              ))}
              <label>
                Metric
                <select
                  value={metric}
                  name="metric"
                  onChange={(e) => change(e.target.value)}
                >
                  {Object.keys(units).map((k) => (
                    <option key={k}>{k}</option>
                  ))}
                </select>
              </label>
              <label>
                Original value
                <input
                  name="value"
                  placeholder="Unknown if empty"
                  maxLength={100}
                  defaultValue={edit?.value || ""}
                />
              </label>
              <label>
                Unit
                <select key={metric} name="unit" defaultValue={edit?.unit}>
                  {units[metric].map((k) => (
                    <option key={k}>{k}</option>
                  ))}
                </select>
              </label>
              <label>
                Basis
                <select
                  key={metric}
                  name="basis"
                  defaultValue={edit?.basis || "Unknown"}
                >
                  {(metric === "Interest"
                    ? ["Unknown", "Fixed", "Variable"]
                    : ["Not applicable"]
                  ).map((k) => (
                    <option key={k}>{k}</option>
                  ))}
                </select>
              </label>
              <label>
                Public source URL
                <input
                  name="source"
                  type="url"
                  placeholder="https://"
                  pattern="https://.+"
                  required
                  defaultValue={edit?.source}
                />
              </label>
              {(["accessed", "effective"] as const).map((k) => (
                <label key={k}>
                  {pretty(k)}
                  <input
                    type="date"
                    required
                    name={k}
                    defaultValue={edit?.[k]}
                  />
                </label>
              ))}
              {(["evidence", "notes"] as const).map((k) => (
                <label key={k}>
                  {pretty(k)}
                  <textarea
                    maxLength={600}
                    name={k}
                    rows={2}
                    required
                    defaultValue={edit?.[k]}
                  />
                </label>
              ))}
            </div>
            <div className="actions">
              <label>
                <input
                  type="checkbox"
                  name="fictional"
                  defaultChecked={edit?.fictional ?? true}
                />{" "}
                Fictional example
              </label>
              <button disabled={message === "Saving…"}>
                {edit ? "Save revision" : "Add observation"}
              </button>
              {edit && (
                <button type="button" className="light" onClick={() => reset()}>
                  Cancel
                </button>
              )}
            </div>
          </form>
        )}
        <p role="status">{error || message}</p>
      </article>
      {a &&
        b &&
        (alike ? (
          <div className="pair">
            {[a, b].map((r) => (
              <article key={r._id}>
                {r.stale && <b>Stale source</b>}
                <Citation item={r} />
              </article>
            ))}
          </div>
        ) : (
          <p role="alert">
            Comparison unavailable. Match product, country, metric, units, rate
            basis and evidence type first.
          </p>
        ))}
      <article>
        <h2>Observations</h2>
        <p>Sources older than {data?.days ?? 90} days are marked stale.</p>
        {items.length === 0 && (
          <p>No observations yet. Add a source to start research.</p>
        )}
        {items.map((r) => (
          <div key={r._id}>
            <Citation item={r} />
            <div className="actions">
              {r.retired ? (
                <b>Retired</b>
              ) : (
                <>
                  <label>
                    <input
                      type="checkbox"
                      checked={compare.includes(r._id)}
                      disabled={
                        compare.length === 2 && !compare.includes(r._id)
                      }
                      onChange={(e) =>
                        select(
                          e.target.checked
                            ? [...compare, r._id]
                            : compare.filter((id) => id !== r._id),
                        )
                      }
                    />{" "}
                    Compare
                  </label>
                  {can && (
                    <>
                      <button
                        className="light"
                        onClick={() => {
                          reset(r);
                          document
                            .getElementById("observation")
                            ?.scrollIntoView();
                        }}
                      >
                        Revise
                      </button>
                      <button
                        className="light"
                        onClick={async () => {
                          try {
                            await write(
                              user,
                              "evidence/" + r._id + "/" + r.revision,
                              "DELETE",
                            );
                            reset();
                            refresh(tick + 1);
                          } catch (e) {
                            set((e as Error).message);
                          }
                        }}
                      >
                        Retire
                      </button>
                    </>
                  )}
                </>
              )}
              {r.stale && <b>Stale source</b>}
              <small>Revision {r.revision}</small>
            </div>
            {r.history.length > 0 && (
              <details>
                <summary>Earlier evidence</summary>
                {r.history.map((h) => (
                  <Citation key={h.revision} item={h} />
                ))}
              </details>
            )}
          </div>
        ))}
      </article>
    </>
  );
}
