import { useState } from "react";
import { Chart, ChartSource, useData, count } from "./Charts";
type Metric = {
  threshold: number;
  matrix: number[][];
  accuracy: number;
  roc_auc: number;
  average_precision: number;
  precision: number;
  recall: number;
  f1: number;
  brier: number;
  calibration: { observed: number[]; estimated: number[] };
};
type Card = {
  version: string;
  family: string;
  active: boolean;
  selected: string;
  sample: Record<string, number>;
  models: Record<
    string,
    { validation: Metric; test: Metric; tradeoff: Metric[] }
  >;
  splits: Record<string, { n: number; positive: number }>;
  bounds: Record<string, number[]>;
  levels: Record<string, number[]>;
  card_sha256: string;
  importance: [string, number][];
  warning: string;
  limitations: string;
  removed: number;
  auc_interval: number[];
  audit: {
    group: string;
    n: number;
    recall: number;
    false_positive_rate: number;
  }[];
};
const pct = (v: number) => (100 * v).toFixed(1) + "%";
const names: Record<string, string> = {
  dummy: "Majority baseline",
  logistic: "Logistic regression",
  tree: "Decision tree",
  forest: "Random forest",
};
type User = { role: string; csrf: string };
async function post(url: string, user: User, body: unknown) {
  const res = await fetch("/api/v1/" + url, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-CSRF-Token": user.csrf },
    body: JSON.stringify(body),
  });
  const r = await res.json();
  if (!res.ok)
    throw Error(
      typeof r.detail === "string"
        ? r.detail
        : "Check each field and use cutoffs between 0 and 1, lowest first.",
    );
  return r.data;
}
function Lab({ card: c, user }: { card: Card; user: User }) {
  const [selected, select] = useState(c.selected),
    [active, activate] = useState(c.active),
    [reviewed, review] = useState(false);
  const [error, warn] = useState(""),
    [busy, setBusy] = useState(false);
  const [result, show] = useState<{
    probability: number;
    band: string;
    version: string;
  }>();
  const [reset, setReset] = useState(0);
  const m = c.models[selected],
    t = m.test,
    [[tn, fp], [fn, tp]] = t.matrix;
  async function run(f: () => Promise<void>) {
    warn("");
    setBusy(true);
    try {
      await f();
    } catch (e) {
      warn((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  function field(k: string, label: string) {
    return (
      <label>
        {label}
        {c.levels[k] ? (
          <select aria-label={label} name={k} defaultValue={c.sample[k]}>
            {c.levels[k].map((x) => (
              <option key={x}>{x}</option>
            ))}
          </select>
        ) : (
          <input
            type="number"
            name={k}
            required
            min={c.bounds[k][0]}
            max={c.bounds[k][1]}
            defaultValue={c.sample[k]}
            step="1"
          />
        )}
      </label>
    );
  }
  return (
    <ChartSource.Provider
      value={"UCI credit cards · Taiwan 2005 · " + c.version}
    >
      <div className="version">
        <h1>Credit risk research</h1>
        <span className="source">
          {active ? "Active simulation" : "Awaiting review"}
        </span>
      </div>
      <p>
        UCI credit cards · Taiwan · Next-month default after September 2005 ·{" "}
        {c.version}
      </p>
      <article>
        <div className="version">
          <h2>Held-out model comparison</h2>
          <a download href={"/api/v1/models/" + c.version + "/card"}>
            Download model card
          </a>
        </div>
        <p>
          30,000 records · {c.removed} duplicate rows removed ·{" "}
          {count(c.splits.train.n)} training · {count(c.splits.validation.n)}{" "}
          validation · {count(c.splits.test.n)} test
        </p>
        <div className="table">
          <table>
            <thead>
              <tr>
                {[
                  "Model",
                  "ROC AUC",
                  "Avg. precision",
                  "Recall",
                  "Precision",
                  "F1",
                  "Accuracy",
                  "Brier",
                ].map((k) => (
                  <th key={k}>{k}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {Object.entries(c.models).map(([key, { test: r }]) => (
                <tr key={key} className={selected === key ? "selected" : ""}>
                  <td>
                    <button
                      className="light"
                      aria-pressed={selected === key}
                      onClick={() => select(key)}
                    >
                      {names[key]}
                    </button>
                  </td>
                  <td>{r.roc_auc.toFixed(3)}</td>
                  <td>{r.average_precision.toFixed(3)}</td>
                  <td>{pct(r.recall)}</td>
                  <td>{pct(r.precision)}</td>
                  <td>{r.f1.toFixed(3)}</td>
                  <td>{pct(r.accuracy)}</td>
                  <td>{r.brier.toFixed(3)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p>
          {names[c.selected]} led on validation average precision. Its test ROC
          AUC has a 95% bootstrap interval of{" "}
          {c.auc_interval.map((n) => n.toFixed(3)).join(" to ")}. Pick a row to
          inspect its results.
        </p>
      </article>
      <div className="pair">
        <article>
          <h2>{names[selected]} · Test results</h2>
          <p>
            Flagged at {pct(t.threshold)} or higher. Each trained model uses its
            validation F1 threshold.
          </p>
          <div className="table">
            <table>
              <thead>
                <tr>
                  <th>Actual outcome</th>
                  <th>Below</th>
                  <th>Flagged</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <th>No default</th>
                  <td>{count(tn)}</td>
                  <td>{count(fp)}</td>
                </tr>
                <tr>
                  <th>Default</th>
                  <td>{count(fn)}</td>
                  <td>{count(tp)}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <p>
            {count(tp)} of {count(fn + tp)} defaults detected. {count(fn)}{" "}
            missed and {count(fp)} false alarms.
          </p>
        </article>
        <Chart
          title="Calibration · predicted vs observed"
          data={[
            {
              x: [0, 1],
              y: [0, 1],
              type: "scatter",
              mode: "lines",
              line: { dash: "dot", color: "#8395a5" },
              name: "Ideal",
            },
            {
              x: t.calibration.estimated,
              y: t.calibration.observed,
              type: "scatter",
              mode: "lines+markers",
              name: "Observed",
            },
          ]}
        />
      </div>
      <div className="pair">
        <Chart
          title="Validation trade-off by threshold"
          data={(["precision", "recall"] as const).map((k) => ({
            name: k,
            x: m.tradeoff.map((d) => d.threshold),
            y: m.tradeoff.map((d) => d[k]),
            type: "scatter",
            mode: "lines",
          }))}
        />
        <article>
          <h2>What influenced {names[c.selected].toLowerCase()}?</h2>
          <p>
            Drop in validation average precision after shuffling each field
            across records. This describes the overall model.
          </p>
          {c.importance.slice(0, 5).map(([k, v]) => (
            <div className="importance" key={k}>
              <span>{k}</span>
              <meter max={c.importance[0][1]} value={Math.max(0, v)} />
              <b>{v.toFixed(4)}</b>
            </div>
          ))}
        </article>
      </div>
      <article>
        <h2>Study limits</h2>
        <p>
          {c.limitations} {c.warning}
        </p>
        <details>
          <summary>Group checks and methodology</summary>
          <p>
            Identifiers and demographic fields were excluded from prediction.
            Matching feature profiles stayed in one partition. Age is used here
            only to check the selected model’s held-out results.
          </p>
          {c.audit.map((g) => (
            <p key={g.group}>
              {g.group} · {g.n} rows · Recall {pct(g.recall)} · False positive
              rate {pct(g.false_positive_rate)}
            </p>
          ))}
          <p>
            Source: I. Yeh, UCI, DOI 10.24432/C55S3H · CC BY 4.0. Group
            differences alone do not establish fairness.
          </p>
        </details>
      </article>
      {!active && (
        <article>
          <h2>Simulation inactive</h2>
          {user.role === "admin" ? (
            <>
              <label>
                <input
                  type="checkbox"
                  checked={reviewed}
                  onChange={(e) => review(e.target.checked)}
                />{" "}
                I reviewed the evaluation and limitations for this local demo.
              </label>
              <button
                disabled={busy || !reviewed}
                onClick={() =>
                  run(async () => {
                    await post("models/" + c.version + "/activate", user, {
                      reviewed,
                      card_sha256: c.card_sha256,
                    });
                    activate(true);
                  })
                }
              >
                Activate {names[c.selected]}
              </button>
            </>
          ) : (
            <p>The demo admin must review and activate this version first.</p>
          )}
        </article>
      )}
      {active && (
        <article>
          <h2>Simulate next-month default</h2>
          <p>
            {names[c.selected]} · NT dollars · Initial values use training
            medians. Use fictional inputs only. Status codes follow the source
            data. Positive codes refer to months of delay.
          </p>
          <form
            key={reset}
            onChange={() => {
              show(undefined);
              warn("");
            }}
            onSubmit={(e) => {
              e.preventDefault();
              const data = new FormData(e.currentTarget);
              show(undefined);
              run(async () => {
                show(
                  await post("risk/predict", user, {
                    model_id: c.version,
                    family: c.family,
                    features: Object.fromEntries(
                      Object.keys(c.sample).map((k) => [
                        k,
                        Number(data.get(k)),
                      ]),
                    ),
                    low: Number(data.get("low")),
                    high: Number(data.get("high")),
                  }),
                );
              });
            }}
          >
            <fieldset disabled={busy}>
              <div className="terms">
                {field("LIMIT_BAL", "Credit limit")}
                <label>
                  Medium from
                  <input
                    type="number"
                    min=".01"
                    max=".98"
                    step=".01"
                    name="low"
                    required
                    defaultValue=".20"
                  />
                </label>
                <label>
                  High from
                  <input
                    type="number"
                    name="high"
                    min=".02"
                    max=".99"
                    step=".01"
                    required
                    defaultValue=".50"
                  />
                </label>
              </div>
              {["September", "August", "July", "June", "May", "April"].map(
                (month, i) => (
                  <div className="terms history-input" key={month}>
                    {field("PAY_" + (i ? i + 1 : 0), month + " status")}
                    {field("BILL_AMT" + (i + 1), month + " bill")}
                    {field("PAY_AMT" + (i + 1), month + " payment")}
                  </div>
                ),
              )}
              <div className="actions">
                <button type="submit">Run simulation</button>
                <button
                  className="light"
                  type="button"
                  onClick={() => {
                    setReset(reset + 1);
                    show(undefined);
                    warn("");
                  }}
                >
                  Reset example
                </button>
              </div>
            </fieldset>
          </form>
          {result && (
            <div role="status" className="simulation">
              <h2>
                {pct(result.probability)} · {result.band} illustrative band
              </h2>
              <p>
                {result.version} · {c.warning} The band cutoffs are separate
                from the test threshold.
              </p>
            </div>
          )}
        </article>
      )}
      {error && <p role="alert">{error}</p>}
    </ChartSource.Provider>
  );
}
export default function Credit({ user }: { user: User }) {
  const { data, error } = useData<Card>("models");
  return error ? (
    <p role="alert">{error}</p>
  ) : data ? (
    <Lab card={data} user={user} />
  ) : (
    <p>Loading evaluation…</p>
  );
}
