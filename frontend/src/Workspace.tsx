import { useEffect, useState, type ReactNode, type FormEvent } from "react";
import "./workspace.css";

type User = {
  email: string;
  role: string;
  permissions: string[];
  csrf: string;
};
import Admin, { Password } from "./Admin";
import Marketing from "./Marketing";
import { Findings } from "./Evidence";
import Reports, { Assistant } from "./Reports";
import Portfolio from "./Portfolio";
type Profile = {
  rows: number;
  accepted: number;
  quarantined: number;
  columns?: Record<
    string,
    { kind: string; nulls: number; null_pct: number; distinct: number }
  >;
  quantiles?: Record<string, number>;
  changes?: Record<string, number>;
  issues: Record<string, number>;
};
type Version = {
  _id: string;
  job: string;
  issue_file?: string;
  state: string;
  contract?: string;
  job_status?: "running";
  rows_checked?: number;
  profile?: Profile;
  sha256: string;
  created: string;
};
type Plan = {
  recipe: string;
  profile: Profile;
  issues: { rule: string; row: number; severity: string }[];
};
async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch("/api/v1" + path, init);
  if (response.status === 204) return undefined as T;
  const body = await response.json();
  if (!response.ok)
    throw Error(
      typeof body.detail === "string"
        ? body.detail
        : "Request failed. Check your input.",
    );
  return body.data;
}
function QualityProfile({ profile }: { profile: Profile }) {
  const fields = Object.entries(profile.columns || {});
  const amounts = profile.quantiles || {};
  return (
    <details>
      <summary>Initial quality profile</summary>
      {fields.length > 0 && (
        <div className="table">
          <table>
            <thead>
              <tr>
                {["Column", "Type", "Missing", "Missing %", "Distinct"].map(
                  (label) => (
                    <th scope="col" key={label}>
                      {label}
                    </th>
                  ),
                )}
              </tr>
            </thead>
            <tbody>
              {fields.map(([name, info]) => (
                <tr key={name}>
                  <th scope="row">{name}</th>
                  <td>{info.kind}</td>
                  <td>{info.nulls.toLocaleString()}</td>
                  <td>{info.null_pct.toFixed(2)}%</td>
                  <td>{info.distinct.toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {amounts["0.5"] !== undefined && (
        <p>
          Amount in INR · min {amounts["0"]} · Q1 {amounts["0.25"]} · median{" "}
          {amounts["0.5"]} · Q3 {amounts["0.75"]} · max {amounts["1"]}
        </p>
      )}
      {Object.entries(profile.issues || {}).map(([rule, count]) => (
        <p key={rule}>
          {rule.replaceAll("_", " ")} · {count.toLocaleString()}
        </p>
      ))}
    </details>
  );
}
function Intake({ user }: { user: User }) {
  const [data, setData] = useState<Version[]>([]);
  const [plan, setPlan] = useState<Plan>();
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const [dayFirst, setDayFirst] = useState(false);
  const [contract, setContract] = useState("transaction-v1");
  const receipt = contract === "receipt-v1";
  const [grouped, setGrouped] = useState(false);
  const [standard, setStandard] = useState(true);
  const headers = { "X-CSRF-Token": user.csrf };
  const refresh = () => api<Version[]>("/datasets").then(setData);
  useEffect(() => {
    refresh().catch((e) => setMsg(e.message));
  }, []);
  const hasQueued = data.some((version) => version.state === "queued");
  useEffect(() => {
    if (!hasQueued || busy) return;
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    async function check() {
      try {
        const versions = await api<Version[]>("/datasets");
        if (active) setData(versions);
      } catch (e) {
        if (active) setMsg((e as Error).message);
      }
      if (active) timer = setTimeout(check, 2000);
    }
    timer = setTimeout(check, 2000);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [hasQueued, busy]);
  const run = async (fn: () => Promise<void>) => {
    setBusy(true);
    setMsg("");
    try {
      await fn();
      await refresh();
    } catch (e) {
      setMsg((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  function upload(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const body = new FormData(e.currentTarget);
    run(async () => {
      setPlan(undefined);
      const result = await api<{ job: string; duplicate: boolean }>(
        "/datasets/import",
        { method: "POST", headers, body },
      );
      for (let i = 0; i < 60; i++) {
        const job = await api<{ status: string; rows_checked?: number }>(
          "/jobs/" + result.job,
        );
        if (job.status === "done") {
          setMsg(
            result.duplicate
              ? "Already uploaded. Reusing the original."
              : "Profile ready for review.",
          );
          return;
        }
        if (job.status === "failed")
          throw Error("Import failed. Original file preserved.");
        if (job.status === "cancelled") {
          setMsg("Import cancelled.");
          return;
        }
        setMsg(
          job.status === "running"
            ? `Checking rows. ${(job.rows_checked || 0).toLocaleString()} checked.`
            : "Waiting for the import worker.",
        );
        await new Promise((resolve) => setTimeout(resolve, 500));
      }
      setMsg("Processing continues in Recent imports.");
    });
  }
  return (
    <div className="intake">
      <h2>Transaction review</h2>
      <article>
        <form className="upload" onSubmit={upload}>
          <label>Dataset type
            <select name="contract" value={contract} onChange={e => setContract(e.target.value)}>
              <option value="transaction-v1">Transactions</option>
              <option value="receipt-v1">Customer payment receipts</option>
            </select>
          </label>
          <label>
            Choose a CSV, JSON or XLSX file
            <input required type="file" accept=".csv,.xlsx,.json" name="file" />
          </label>
          <details style={{ width: "100%" }}>
            <summary>Map custom column names</summary>
            <label>
              {receipt ? "Source names for receipt ID, customer ID, payment date, amount and channel" : "Source names for transaction ID, customer ID, date, amount, source and event key"}
              <input
                key={contract}
                  name="mapping"
                maxLength={400}
                placeholder={receipt ? "receipt,client,day,value,channel" : "txn_id,client,day,value,channel,key"}
              />
            </label>
            <p>
              Enter all {receipt ? "five" : "six"} names in this order, separated by commas. File
              columns can appear in any order. Leave blank for the sample names.
            </p>
          </details>
          <button disabled={busy}>
            {busy ? "Working…" : "Upload & check"}
          </button>
        </form>
        <details>
          <summary>Required fields and sample</summary>
          <code>{receipt ? "receipt_id,customer_id,payment_date,amount,channel" : "external_id,customer_id,date,amount,source,event_key"}</code>
          <p>
            Use synthetic data only. {receipt ? "Each receipt ID identifies one payment. Receipts appear in reviewed transaction analytics after publication." : "The sample has seven deliberate issues."}
          </p>
          <a download href={receipt ? "/receipts.csv" : "/sample.csv"}>
            Download sample CSV
          </a>
        </details>
        <div role="status">{msg}</div>
      </article>
      {plan && (
        <article>
          <small>REVIEW BEFORE PUBLISHING</small>
          <h2>
            {plan.profile.accepted} accepted · {plan.profile.quarantined}{" "}
            quarantined
          </h2>
          <p>
            Trim text, keep the first key and set aside invalid rows
            {standard
              ? ", lowercase sources and mark blank sources as unknown"
              : ""}
            . The original stays unchanged.
          </p>
          {Object.entries(plan.profile.changes || {}).map(([rule, total]) => (
            <p key={rule}>
              {rule.replaceAll("_", " ")} · {total} rows
            </p>
          ))}
          {plan.profile.quarantined > 0 && (
            <p>
              <a href={"/api/v1/recipes/" + plan.recipe + "/quarantine.csv"}>
                Download quarantined record numbers and reasons (CSV)
              </a>
              {" "}Correct the listed records in a copy of your source, then upload it for a new review. Record 1 is the first data row.
            </p>
          )}
          {plan.issues.length === 100 && (
            <p>Showing the first 100 issues from this preview.</p>
          )}
          <ul>
            {plan.issues.map((i, n) => (
              <li key={n}>
                Record {i.row + 1} · {i.rule.replaceAll("_", " ")} ({i.severity}
                )
              </li>
            ))}
          </ul>
          <button
            disabled={busy || !plan.profile.accepted}
            onClick={() =>
              run(async () => {
                const path = "/recipes/" + plan.recipe;
                await api(path + "/approve", { method: "POST", headers });
                setMsg("Publishing reviewed transactions. Large files can take several minutes.");
                await api(path + "/publish", { method: "POST", headers });
                setPlan(undefined);
                setMsg(
                  "Published reviewed transactions. Demo loan totals stay separate.",
                );
              })
            }
          >
            Approve & publish
          </button>{" "}
          <button className="light" onClick={() => setPlan(undefined)}>
            Cancel
          </button>
        </article>
      )}
      {data.length > 0 && (
        <>
          <div className="version">
            <h2>Recent imports</h2>
            <button
              className="light"
              disabled={busy}
              onClick={() => run(refresh)}
            >
              Refresh
            </button>
          </div>
          <label>
            <input
              type="checkbox"
              checked={standard}
              disabled={!!plan || busy}
              onChange={(e) => setStandard(e.target.checked)}
            />{" "}
            Standardize source names
          </label>
          <label>
            <input
              type="checkbox"
              checked={dayFirst}
              disabled={!!plan || busy}
              onChange={(e) => setDayFirst(e.target.checked)}
            />{" "}
            Read DD/MM/YYYY dates as day first
          </label>
          <label>
            <input
              type="checkbox"
              checked={grouped}
              disabled={!!plan || busy}
              onChange={(e) => setGrouped(e.target.checked)}
            />{" "}
            Convert grouped amounts such as 1,25,000.50
          </label>
        </>
      )}
      {data.map((v) => (
        <article className="version" key={v._id}>
          <div style={{ minWidth: 0 }}>
            <small>
              {(v.job_status || v.state).toUpperCase()} ·{" "}
              {v.sha256.slice(0, 10)} · {v.contract === "receipt-v1" ? "Receipts" : "Transactions"}
            </small>
            <div>{new Date(v.created).toLocaleString()}</div>
            {v.job_status === "running" && (
              <p>{(v.rows_checked || 0).toLocaleString()} rows checked</p>
            )}
            {v.profile && (
              <>
                <p>
                  {v.profile.rows} rows · {v.profile.quarantined} quarantined
                </p>
                <QualityProfile profile={v.profile} />
              </>
            )}
          </div>
          {v.issue_file && (
            <a href={"/api/v1/versions/" + v._id + "/issues.csv"}>
              Issue report &darr;
            </a>
          )}
          {["queued", "failed", "cancelled"].includes(v.state) && (
            <button
              disabled={busy}
              onClick={() =>
                run(async () => {
                  await api(
                    "/jobs/" +
                      v.job +
                      (v.state === "queued" ? "/cancel" : "/retry"),
                    { method: "POST", headers },
                  );
                  setMsg("Job updated.");
                })
              }
            >
              {v.state === "queued" ? "Cancel" : "Retry"}
            </button>
          )}
          {v.state === "review" && (
            <button
              disabled={busy}
              onClick={() =>
                run(async () => {
                  setPlan(
                    await api<Plan>(
                      "/versions/" +
                        v._id +
                        "/recipes?" +
                        new URLSearchParams({
                          standardize: String(standard),
                          day_first: String(dayFirst),
                          grouped: String(grouped),
                        }),
                      { method: "POST", headers },
                    ),
                  );
                })
              }
            >
              Preview cleaning
            </button>
          )}
        </article>
      ))}
    </div>
  );
}

function LoginPassword() {
  const [visible, setVisible] = useState(false);
  const action = visible ? "Hide password" : "Show password";
  return (
    <div>
      <label htmlFor="login-password">Password</label>
      <div className="login-password-field">
        <input id="login-password" required name="password"
          type={visible ? "text" : "password"} autoComplete="current-password" />
        <button type="button" aria-label={action} title={action}
          onClick={() => setVisible(!visible)}>
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none"
            stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
            <path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12Z" />
            <circle cx="12" cy="12" r="3" />
            {visible && <path d="m3 3 18 18" />}
          </svg>
        </button>
      </div>
    </div>
  );
}

export default function Workspace({ research }: { research: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);

  const [error, setError] = useState("");
  const [study, setStudy] = useState(false);
  const [panel, show] = useState("main");
  const navigate = (view: string) => {
    setStudy(false);
    setError("");
    show(view);
  };
  useEffect(() => {
    if (!user) return;
    let active = true;
    async function check() {
      try {
        const response = await fetch("/api/v1/auth/me", { cache: "no-store" });
        if (active && response.status === 401) {
          setUser(null);
          navigate("main");
          setError("Session ended. Please sign in again.");
        }
      } catch {
        /* A temporary connection failure does not revoke a session. */
      }
    }
    const timer = window.setInterval(check, 30000);
    window.addEventListener("focus", check);
    return () => {
      active = false;
      clearInterval(timer);
      window.removeEventListener("focus", check);
    };
  }, [user]);
  const [pending, setPending] = useState(true);
  const load = async () => {
    const me = await api<User>("/auth/me");
    setUser(me);
  };
  useEffect(() => {
    load()
      .catch(() => {})
      .finally(() => setPending(false));
  }, []);
  async function login(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setPending(true);
    setError("");
    const form = new FormData(e.currentTarget);
    try {
      await api("/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(Object.fromEntries(form)),
      });
      await load();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setPending(false);
    }
  }
  return (
    <div className="shell">
      <nav>
        <b>
          <i aria-hidden="true">◩</i> FinSight 360
        </b>
        <button className="light" onClick={() => setStudy(!study)}>
          {study ? "Workspace" : "Research data"}
        </button>
        {user &&
          ["analyst", "manager", "marketing", "admin"].includes(user.role) && (
            <button
              className="light"
              onClick={() =>
                navigate(panel === "assistant" ? "main" : "assistant")
              }
            >
              {panel === "assistant" ? "Back to dashboard" : "Assistant"}
            </button>
          )}
        {user && user.role !== "auditor" && (
          <button
            className="light"
            onClick={() => navigate(panel === "reports" ? "main" : "reports")}
          >
            {panel === "reports" ? "Back to dashboard" : "Reports"}
          </button>
        )}
        {user?.permissions.includes("import") && (
          <button
            className="light"
            onClick={() =>
              navigate(panel === "marketing" ? "main" : "marketing")
            }
          >
            {panel === "marketing" ? "Portfolio" : "Marketing"}
          </button>
        )}
        {user?.role === "manager" && (
          <button
            className="light"
            onClick={() => navigate(panel === "findings" ? "main" : "findings")}
          >
            {panel === "findings" ? "Portfolio" : "Findings"}
          </button>
        )}
        {user?.permissions.includes("manage") && (
          <button
            className="light"
            onClick={() => navigate(panel === "admin" ? "main" : "admin")}
          >
            {panel === "admin" ? "Portfolio" : "Administration"}
          </button>
        )}
        {user && (
          <button
            className="light"
            onClick={() => navigate(panel === "password" ? "main" : "password")}
          >
            {panel === "password" ? "Back" : "Account"}
          </button>
        )}
        {user && (
          <button
            className="light"
            onClick={async () => {
              try {
                await api("/auth/logout", {
                  method: "POST",
                  headers: { "X-CSRF-Token": user.csrf },
                });
                setUser(null);
                navigate("main");
              } catch (e) {
                setError((e as Error).message);
              }
            }}
          >
            Sign out
          </button>
        )}
      </nav>
      {error && <p role="alert">{error}</p>}
      {study ? (
        research
      ) : !user ? (
        <div className="access">
          <div className="intro">
            <small>FINANCIAL ANALYTICS</small>
            <h1>
              Trace the numbers
              <br />
              behind every loan.
            </h1>
            <p>
              Review a simulated loan portfolio, inspect data quality and
              publish verified transactions.
            </p>
            <svg viewBox="0 0 380 94" role="presentation">
              {[28, 38, 31, 44, 51, 36, 56, 52, 70, 59, 74, 87].map((h, i) => (
                <rect
                  key={i}
                  x={i * 32}
                  y={90 - h}
                  width={21}
                  height={h}
                  rx={3}
                  fill={i === 11 ? "#75ebc2" : "#326276"}
                />
              ))}
            </svg>
          </div>
          <form onSubmit={login} className="login">
            <small>LOCAL DEMO</small>
            <h2>Sign in</h2>
            <label>
              Email
              <input
                required
                type="email"
                name="email"
                autoComplete="username"
                defaultValue="analyst@gmail.com"
              />
            </label>
            <LoginPassword />
            <button disabled={pending}>
              {pending ? "Checking…" : "Open workspace →"}
            </button>
            <p>
              Use the credentials generated on this computer. The research
              summaries are open to everyone.
            </p>
          </form>
        </div>
      ) : (
        <>
          <small>{user.role.toUpperCase()} / LOCAL DEMO</small>
          {panel === "password" ? (
            <Password user={user} />
          ) : panel === "assistant" ? (
            <Assistant csrf={user.csrf} />
          ) : panel === "reports" ? (
            <Reports csrf={user.csrf} />
          ) : user.role === "marketing" ||
            (panel === "marketing" && user.permissions.includes("import")) ? (
            <Marketing user={user} />
          ) : panel === "findings" && user.role === "manager" ? (
            <Findings user={user} />
          ) : user.role === "auditor" ||
            (panel === "admin" && user.permissions.includes("manage")) ? (
            <Admin user={user} />
          ) : user.permissions.includes("portfolio") ? (
            <Portfolio user={user} imports={<Intake user={user} />} />
          ) : (
            <p>Your role currently has access to public research only.</p>
          )}
        </>
      )}
    </div>
  );
}
