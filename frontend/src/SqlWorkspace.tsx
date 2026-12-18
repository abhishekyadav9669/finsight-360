import { useState } from "react";
import { useData, count } from "./Charts";
import "./sql.css";
type Query = { name: string; sql: string; _id?: string; version?: string };
type Catalog = {
  version: string;
  as_of: string;
  start: string;
  examples: Query[];
  schema: Record<string, { columns: string[]; rows: number }>;
};
type Output = {
  columns: string[];
  rows: (string | number | null)[][];
  truncated: boolean;
  duration_ms: number;
};

function Editor({ catalog: c, csrf }: { catalog: Catalog; csrf: string }) {
  const [sql, edit] = useState(c.examples[0].sql);
  const [name, rename] = useState("");
  const [selected, pick] = useState("0");
  const [out, result] = useState<Output>();
  const [page, move] = useState(0),
    [version, refresh] = useState(0);
  const [busy, setBusy] = useState(""),
    [message, notify] = useState(""),
    [error, warn] = useState("");
  const saved = useData<Query[]>("sql/saved?refresh=" + version);
  const choices = [...c.examples, ...(saved.data || [])];
  const current = selected !== "" ? choices[Number(selected)] : undefined;
  function change(value: string) {
    edit(value);
    move(0);
    result(undefined);
    notify("");
    warn("");
  }
  async function run(action: string) {
    if (busy) return;
    setBusy(action);
    warn("");
    notify("");
    if (action === "execute") {
      move(0);
      result(undefined);
    }
    try {
      const remove = action === "delete";
      const endpoint = remove ? "saved/" + current?._id : action;
      const res = await fetch("/api/v1/sql/" + endpoint, {
        method: remove ? "DELETE" : "POST",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf },
        body: remove
          ? undefined
          : JSON.stringify({
              sql,
              version: c.version,
              ...(action === "saved" ? { name: name.trim() } : {}),
            }),
      });
      if (!res.ok) {
        const failure = await res.json();
        throw Error(
          typeof failure.detail === "string"
            ? failure.detail
            : "Check your query and refresh the workspace.",
        );
      }
      if (action === "export") {
        const link = document.createElement("a");
        link.href = URL.createObjectURL(await res.blob());
        link.download = "FinSight_query.csv";
        link.click();
        setTimeout(() => URL.revokeObjectURL(link.href), 1000);
      } else if (action === "execute") {
        result((await res.json()).data);
      } else {
        refresh((v) => v + 1);
        pick("");
        notify(remove ? "Query removed." : "Query saved to your account.");
        if (remove) rename("");
      }
    } catch (e) {
      warn((e as Error).message);
    } finally {
      setBusy("");
    }
  }
  const valid = Boolean(sql.trim() && !busy);
  const existing = saved.data?.some(
    (q) => q.name.toLowerCase() === name.trim().toLowerCase(),
  );
  return (
    <>
      <div className="version">
        <h1>SQL workspace</h1>
        <span className="source">Read only · DuckDB</span>
      </div>
      <p>
        Full synthetic portfolio · {c.start} to {c.as_of} · Snapshot{" "}
        {c.version.slice(0, 8)} · INR
      </p>
      <div className="sql-grid">
        <article className="relations">
          <h2>Tables</h2>
          <div className="relations-list">
            {Object.entries(c.schema).map(([table, info]) => (
              <details key={table}>
                <summary>
                  {table}
                  <span>{count(info.rows)}</span>
                </summary>
                <p>{info.columns.join(", ")}</p>
                <button
                  className="light"
                  disabled={!!busy}
                  onClick={() => {
                    pick("");
                    rename("");
                    change("SELECT * FROM " + table + " LIMIT 25");
                  }}
                >
                  Use table
                </button>
              </details>
            ))}
          </div>
        </article>
        <article className="sql-main">
          <div className="version">
            <h2>Query editor</h2>
            <select
              aria-label="Load query"
              value={selected}
              disabled={!!busy}
              onChange={(e) => {
                const k = e.target.value;
                pick(k);
                if (k !== "") {
                  const q = choices[Number(k)];
                  change(q.sql);
                  rename(q._id ? q.name : "");
                  if (q.version && q.version !== c.version)
                    notify("Review this saved query for the current snapshot.");
                } else {
                  rename("");
                  change("");
                }
              }}
            >
              <option value="">Custom query</option>
              <optgroup label="Examples">
                {c.examples.map((q, i) => (
                  <option key={q.name} value={i}>
                    {q.name}
                  </option>
                ))}
              </optgroup>
              <optgroup label="Saved queries">
                {saved.data?.map((q, i) => (
                  <option key={q._id} value={c.examples.length + i}>
                    {q.name}
                  </option>
                ))}
              </optgroup>
            </select>
          </div>
          <textarea
            aria-label="SQL query"
            disabled={!!busy}
            maxLength={4000}
            value={sql}
            spellCheck={false}
            onChange={(e) => {
              pick("");
              change(e.target.value);
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter" && (e.ctrlKey || e.metaKey) && valid) {
                e.preventDefault();
                void run("execute");
              }
            }}
          />
          <div className="version">
            <div className="actions">
              <button disabled={!valid} onClick={() => run("execute")}>
                {busy === "execute" ? "Running…" : "Run query"}
              </button>
              <button
                className="light"
                disabled={!valid || !out}
                onClick={() => run("export")}
              >
                Download CSV
              </button>
            </div>
            <span>Ctrl + Enter</span>
          </div>
          <p>One SELECT or WITH query · 5 seconds · Up to 1,000 rows or 1 MB</p>
          <div className="actions save-query">
            <input
              aria-label="Query name"
              maxLength={60}
              disabled={!!busy}
              value={name}
              placeholder="Name your query"
              onChange={(e) => rename(e.target.value)}
            />
            <button
              className="light"
              disabled={!valid || !name.trim() || !saved.data}
              onClick={() => run("saved")}
            >
              {existing ? "Update query" : "Save query"}
            </button>
            {current?._id && (
              <button
                className="light"
                disabled={!!busy}
                onClick={() => run("delete")}
              >
                Remove saved query
              </button>
            )}
          </div>
          {(error || saved.error) && <p role="alert">{error || saved.error}</p>}
          <div role="status">{message}</div>
          {out ? (
            <>
              <div className="version">
                <h2>Results</h2>
                <span>
                  {count(out.rows.length)} rows · {out.duration_ms} ms
                </span>
              </div>
              {out.truncated && (
                <p>
                  Preview limit reached. CSV uses the same limit. Narrow your
                  selection for a smaller result.
                </p>
              )}
              <div className="table">
                <table>
                  <thead>
                    <tr>
                      {out.columns.map((col, i) => (
                        <th key={i}>{col}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {out.rows.slice(page * 20, page * 20 + 20).map((row, i) => (
                      <tr key={i}>
                        {row.map((v, j) => (
                          <td key={j}>{v ?? "—"}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {!out.rows.length && <p>No matching rows.</p>}
              {out.rows.length > 20 && (
                <div className="actions">
                  <button
                    className="light"
                    disabled={page === 0}
                    onClick={() => move(page - 1)}
                  >
                    Previous
                  </button>
                  {page + 1} / {Math.ceil(out.rows.length / 20)}
                  <button
                    className="light"
                    disabled={(page + 1) * 20 >= out.rows.length}
                    onClick={() => move(page + 1)}
                  >
                    Next
                  </button>
                </div>
              )}
            </>
          ) : (
            <p>
              Run a query to preview results. Only save SQL that is safe to
              store in your account.
            </p>
          )}
        </article>
      </div>
    </>
  );
}
export default function SqlWorkspace({ csrf }: { csrf: string }) {
  const { data, error } = useData<Catalog>("sql/catalog");
  return error ? (
    <p role="alert">{error}</p>
  ) : data ? (
    <Editor catalog={data} csrf={csrf} />
  ) : (
    <p role="status">Preparing the read-only snapshot…</p>
  );
}
