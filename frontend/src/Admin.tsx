import { useState, type FormEvent } from "react";
import { useData, count, pretty } from "./Charts";
import "./admin.css";

type User = {
  role: string;
  email: string;
  csrf: string;
  permissions: string[];
};
type Summary = {
  services: {
    ready: boolean;
    database: boolean;
    storage: boolean;
    free_mb: number | null;
    worker: string;
    heartbeat_seconds: number | null;
  };
  reports_pending: number;
  accounts: number;
  queued: number;
  failed: number;
  events: number;
  as_of: string;
  snapshot: string;
  counts: Record<string, number>;
  versions: number;
  published: number;
  model?: { version: string; selected: string; test: number; active: boolean };
};
type Row = {
  email: string;
  role: string;
  active: boolean;
  last_login?: string;
  created: string;
  status: string;
  _id: string;
  owner: string;
  attempts?: number;
  at: string;
  actor: string;
  target?: string;
  action: string;
  before_role?: string;
  after_role?: string;
  before_active?: boolean;
  after_active?: boolean;
  job?: string;
  version?: string;
  sessions_revoked?: number;
  duration_ms?: number;
  session_minutes?: number;
  upload_mb?: number;
  report_days?: number;
};
type List = { items: Row[]; total: number; size: number; page: number };
type Role = { code: string; permissions: string[] };
type Limits = {
  assistant_enabled: boolean;
  upload_mb: number;
  report_days: number;
  session_minutes: number;
};
type Call = (path: string, method: string, body?: object) => Promise<void>;
type Mutation = {
  path: string;
  method: string;
  body?: object;
  label: string;
  note: string;
};
const when = (d?: string) =>
  d
    ? new Date(d).toLocaleString("en-IN", {
        dateStyle: "medium",
        timeStyle: "short",
      })
    : "—";
const choices = ["analyst", "manager", "risk", "marketing", "auditor", "admin"];
const RoleField = ({ role }: { role: string }) => (
  <label>
    Role
    <select name="role" defaultValue={role}>
      {choices.map((v) => (
        <option key={v} value={v}>
          {pretty(v)}
        </option>
      ))}
    </select>
  </label>
);
async function write(user: User, path: string, method: string, body?: object) {
  const res = await fetch("/api/v1/" + path, {
    method,
    headers: { "Content-Type": "application/json", "X-CSRF-Token": user.csrf },
    body: body ? JSON.stringify(body) : undefined,
  });
  const r = await res.json();
  if (!res.ok)
    throw Error(
      res.status === 401
        ? "Your session ended. Sign in again."
        : r.detail || "Could not save changes.",
    );
  return r.data;
}
export function Password({ user }: { user: User }) {
  const [info, note] = useState(""),
    [error, warn] = useState(""),
    [busy, setBusy] = useState(false);
  async function change(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const data = new FormData(form);
    note("");
    warn("");
    if (data.get("new") !== data.get("repeat")) {
      warn("The new passwords do not match.");
      return;
    }
    setBusy(true);
    try {
      const r = await write(user, "auth/change-password", "POST", {
        current: data.get("current"),
        new: data.get("new"),
      });
      form.reset();
      note(
        "Password changed. Other sessions signed out: " +
          r.sessions_revoked +
          ".",
      );
    } catch (e) {
      warn((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="workspace">
      <article className="account">
        <h1>Change password</h1>
        <p>
          {user.email} · {pretty(user.role)}
        </p>
        <p>
          Use at least 12 characters. Other sessions will be signed out. Your
          original demo login file will still show the old password.
        </p>
        <form onSubmit={change}>
          <label>
            Current password
            <input
              name="current"
              autoComplete="current-password"
              type="password"
              required
            />
          </label>
          <label>
            New password
            <input
              name="new"
              autoComplete="new-password"
              type="password"
              minLength={12}
              maxLength={256}
              required
            />
          </label>
          <label>
            Repeat new password
            <input
              name="repeat"
              autoComplete="new-password"
              type="password"
              minLength={12}
              maxLength={256}
              required
            />
          </label>
          <button disabled={busy}>Update password</button>
        </form>
        {error && <p role="alert">{error}</p>}
        <p role="status">{info}</p>
      </article>
    </div>
  );
}
function Label({ value }: { value: string }) {
  return <span className={"tag " + value}>{pretty(value)}</span>;
}
function details(r: Row) {
  if (r.after_role)
    return [
      r.before_role ? pretty(r.before_role) + " → " : "",
      pretty(r.after_role),
      r.after_active ? " · active" : " · disabled",
    ].join("");
  if (r.session_minutes)
    return (
      r.session_minutes +
      " min · " +
      r.upload_mb +
      " MB" +
      (r.report_days ? " / Reports " + r.report_days + " days" : "")
    );
  if (r.job) return "Job " + r.job.slice(0, 8);
  if (r.duration_ms != null) return r.status + " · " + r.duration_ms + " ms";
  if (r.sessions_revoked != null)
    return r.sessions_revoked + " sessions revoked";
  return r.version?.slice(0, 12) || "—";
}
function Batch({
  tab,
  user,
  tick,
  call,
  busy,
}: {
  tab: string;
  user: User;
  tick: number;
  call: Call;
  busy: boolean;
}) {
  const [filter, search] = useState(""),
    [page, move] = useState(1),
    [edit, select] = useState<Row | null>(),
    [ask, confirm] = useState<Mutation>();
  const query = tab === "Users" ? "q" : tab === "Jobs" ? "status" : "action";
  const suffix = query + "=" + encodeURIComponent(filter.trim());
  const { data: d, error } = useData<List>(
    "admin/" +
      tab.toLowerCase() +
      "?page=" +
      page +
      "&refresh=" +
      tick +
      "&" +
      suffix,
  );
  const isUsers = tab === "Users",
    jobs = tab === "Jobs";
  function updateFilter(value: string) {
    search(value);
    move(1);
    confirm(undefined);
    select(undefined);
  }
  async function send(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const data = new FormData(e.currentTarget);
    if (edit) {
      const active = data.get("active") === "on";
      const role = String(data.get("role"));
      if (active === edit.active && role === edit.role) {
        select(undefined);
        return;
      }
      confirm({
        path: "users/" + encodeURIComponent(edit.email),
        method: "PATCH",
        body: {
          role,
          active,
          previous_active: edit.active,
          previous_role: edit.role,
        },
        label: "Confirm access change",
        note:
          edit.email +
          " will be " +
          (active ? "active" : "disabled") +
          " with the " +
          role +
          " role. All existing sessions will end.",
      });
    } else {
      await call("users", "POST", {
        email: String(data.get("alias")) + "@demo.invalid",
        role: data.get("role"),
        password: data.get("password"),
      });
      select(undefined);
      updateFilter("");
    }
  }
  return (
    <article>
      <div className="version">
        <h2>
          {isUsers ? "User accounts" : jobs ? "Import jobs" : "Audit history"}
          {d ? " · " + count(d.total) : ""}
        </h2>
        <div className="actions">
          {jobs ? (
            <select
              aria-label="Job status"
              value={filter}
              onChange={(e) => updateFilter(e.target.value)}
            >
              <option value="">All statuses</option>
              {["queued", "running", "failed", "cancelled", "done"].map((k) => (
                <option key={k} value={k}>
                  {pretty(k)}
                </option>
              ))}
            </select>
          ) : (
            <input
              type="search"
              aria-label={isUsers ? "Find user" : "Filter actions"}
              placeholder={isUsers ? "Find by email" : "Filter by action"}
              value={filter}
              onChange={(e) => updateFilter(e.target.value)}
            />
          )}
          {isUsers ? (
            <button
              onClick={() => {
                select(null);
                confirm(undefined);
              }}
            >
              Create user
            </button>
          ) : (
            !jobs && (
              <a download href={"/api/v1/admin/audit.csv?" + suffix}>
                Export CSV
              </a>
            )
          )}
        </div>
      </div>
      {!isUsers && !jobs && (
        <p>
          Export includes the latest 5,000 matching events. Private inputs and
          session tokens are excluded.
        </p>
      )}
      {edit !== undefined && !ask && (
        <form
          className="editor"
          key={edit?.email || "new"}
          onSubmit={(e) => void send(e).catch(() => {})}
        >
          <h2>{edit ? "Edit " + edit.email : "Create demo account"}</h2>
          <div className="admin-fields">
            {!edit && (
              <label>
                Username
                <div className="alias">
                  <input
                    name="alias"
                    autoComplete="off"
                    pattern="[a-zA-Z0-9][a-zA-Z0-9._\-]{0,63}"
                    required
                    maxLength={64}
                  />
                  <span>@demo.invalid</span>
                </div>
              </label>
            )}
            <RoleField role={edit?.role || "analyst"} />
            {edit ? (
              <label className="check">
                <input
                  type="checkbox"
                  name="active"
                  defaultChecked={edit.active}
                />{" "}
                Account active
              </label>
            ) : (
              <label>
                Initial password
                <input
                  type="password"
                  autoComplete="new-password"
                  name="password"
                  required
                  minLength={12}
                  maxLength={256}
                  placeholder="At least 12 characters"
                />
              </label>
            )}
          </div>
          <div className="actions">
            <button disabled={busy}>
              {edit ? "Review change" : "Create account"}
            </button>
            <button
              type="button"
              className="light"
              onClick={() => select(undefined)}
            >
              Cancel
            </button>
          </div>
        </form>
      )}
      {ask && (
        <div className="editor">
          <p>{ask.note}</p>
          <div className="actions">
            <button
              disabled={busy}
              onClick={() =>
                call(ask.path, ask.method, ask.body)
                  .then(() => {
                    confirm(undefined);
                    select(undefined);
                    move(1);
                  })
                  .catch(() => {})
              }
            >
              {ask.label}
            </button>
            <button
              className="light"
              onClick={() => {
                select(undefined);
                confirm(undefined);
              }}
            >
              Keep unchanged
            </button>
          </div>
        </div>
      )}
      {error ? (
        <p role="alert">{error}</p>
      ) : !d ? (
        <p>Loading records…</p>
      ) : d.items.length === 0 ? (
        <p>No records match this view.</p>
      ) : (
        <div className="table">
          <table>
            <thead>
              <tr>
                {(isUsers
                  ? ["Account", "Role", "Status", "Last login", "Access"]
                  : jobs
                    ? [
                        "Job",
                        "Owner",
                        "Created",
                        "Attempts",
                        "Status",
                        "Action",
                      ]
                    : ["Time", "Action", "Actor", "Target", "Details"]
                ).map((k) => (
                  <th key={k}>{k}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {d.items.map((r, i) => (
                <tr key={r.email || r._id || i}>
                  {isUsers ? (
                    <>
                      <td>{r.email}</td>
                      <td>{pretty(r.role)}</td>
                      <td>
                        <Label value={r.active ? "active" : "disabled"} />
                      </td>
                      <td>{when(r.last_login)}</td>
                      <td>
                        {r.email === user.email ? (
                          "You"
                        ) : (
                          <button
                            className="light"
                            onClick={() => {
                              select(r);
                              confirm(undefined);
                            }}
                          >
                            Edit
                          </button>
                        )}
                      </td>
                    </>
                  ) : jobs ? (
                    <>
                      <td title={r._id}>{r._id.slice(0, 8)}</td>
                      <td>{r.owner}</td>
                      <td>{when(r.created)}</td>
                      <td>{r.attempts || 0}</td>
                      <td>
                        <Label value={r.status} />
                      </td>
                      <td>
                        {r.status === "done" ? (
                          "Complete"
                        ) : (
                          <button
                            className="light"
                            onClick={() => {
                              const action = ["failed", "cancelled"].includes(
                                r.status,
                              )
                                ? "retry"
                                : "cancel";
                              confirm({
                                path: "jobs/" + r._id + "/" + action,
                                method: "POST",
                                label: "Confirm " + action,
                                note:
                                  pretty(action) +
                                  " job " +
                                  r._id.slice(0, 8) +
                                  " for " +
                                  r.owner +
                                  "? The original file is retained.",
                              });
                            }}
                          >
                            {["failed", "cancelled"].includes(r.status)
                              ? "Retry"
                              : "Cancel"}
                          </button>
                        )}
                      </td>
                    </>
                  ) : (
                    <>
                      <td>{when(r.at)}</td>
                      <td>
                        <code>{r.action}</code>
                      </td>
                      <td>{r.actor}</td>
                      <td>{r.target || "—"}</td>
                      <td>{details(r)}</td>
                    </>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {d && (page > 1 || d.total > d.size) && (
        <div className="actions">
          <button
            className="light"
            disabled={page === 1}
            onClick={() => move(page - 1)}
          >
            Previous
          </button>
          Page {page} of {Math.max(page, Math.ceil(d.total / d.size))}
          <button
            className="light"
            disabled={d.total <= page * d.size}
            onClick={() => move(page + 1)}
          >
            Next
          </button>
        </div>
      )}
    </article>
  );
}
function Settings({
  tick,
  call,
  busy,
}: {
  tick: number;
  call: Call;
  busy: boolean;
}) {
  const { data, error } = useData<Limits>("admin/settings?v=" + tick);
  const roles = useData<Role[]>("admin/roles");
  if (!data) return <p>{error || "Loading settings…"}</p>;
  return (
    <div className="pair">
      <article>
        <h2>Session and upload limits</h2>
        <p>Changes apply to future sign-ins and uploads.</p>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            const d = new FormData(e.currentTarget);
            void call("settings", "PATCH", {
              session_minutes: Number(d.get("minutes")),
              upload_mb: Number(d.get("mb")),
              report_days: Number(d.get("report_days")),
              assistant_enabled: d.has("assistant"),
            }).catch(() => {});
          }}
        >
          <label>
            Session duration in minutes
            <input
              type="number"
              min={15}
              max={1440}
              required
              name="minutes"
              defaultValue={data.session_minutes}
            />
          </label>
          <label>
            Maximum upload in MB
            <input
              type="number"
              min={1}
              max={50}
              name="mb"
              required
              defaultValue={data.upload_mb}
            />
          </label>
          <label>
            Report retention in days
            <input
              name="report_days"
              type="number"
              min={1}
              max={90}
              required
              defaultValue={data.report_days}
            />
          </label>
          <p>
            Choose 1 to 90 days for newly generated files. Existing files keep
            their expiry dates.
          </p>
          <label>
            <input
              type="checkbox"
              name="assistant"
              defaultChecked={data.assistant_enabled}
            />{" "}
            Enable local data assistant
          </label>
          <p>
            Answers use approved metrics only. Changes take effect immediately.
          </p>
          <button disabled={busy}>Apply limits</button>
        </form>
      </article>
      <article>
        <h2>Role permissions</h2>
        {roles.error ||
          roles.data?.map((r) => (
            <p key={r.code}>
              <b>{pretty(r.code)}</b> · {r.permissions.map(pretty).join(", ")}
            </p>
          ))}
      </article>
    </div>
  );
}
export default function Admin({ user }: { user: User }) {
  const full = user.permissions.includes("manage");
  const [tab, go] = useState(full ? "Users" : "Audit"),
    [tick, refresh] = useState(0),
    [busy, wait] = useState(false),
    [msg, note] = useState(""),
    [error, warn] = useState("");
  const { data: d, error: problem } = useData<Summary>(
    "admin/summary?v=" + tick,
  );
  const call: Call = async (path, method, body) => {
    wait(true);
    warn("");
    note("");
    try {
      const result = await write(user, "admin/" + path, method, body);
      note(
        path === "users"
          ? "Created " + result.email + "."
          : path === "settings"
            ? "Limits saved."
            : path.startsWith("jobs/")
              ? "Job is now " + result.status + "."
              : "Access updated. Sessions revoked: " +
                result.sessions_revoked +
                ".",
      );
      refresh((n) => n + 1);
    } catch (e) {
      warn((e as Error).message);
      throw e;
    } finally {
      wait(false);
    }
  };
  return (
    <div className="workspace administration">
      <div className="version">
        <h1>{full ? "Administration" : "Audit and evidence"}</h1>
        <button
          className="light"
          disabled={busy}
          onClick={() => refresh((n) => n + 1)}
        >
          Refresh
        </button>
      </div>
      {problem && <p role="alert">{problem}</p>}
      {d && (
        <div className="numbers">
          {[
            ["Active users", d.accounts],
            ["Open jobs", d.queued],
            ["Failed jobs", d.failed],
            ["Audit events", d.events],
          ].map(([key, v]) => (
            <article key={key}>
              <small>{key}</small>
              <b>{count(v)}</b>
            </article>
          ))}
        </div>
      )}
      <div className="switches">
        {(full
          ? ["Users", "Jobs", "Audit", "Evidence", "Settings"]
          : ["Audit", "Evidence"]
        ).map((x) => (
          <button
            key={x}
            disabled={busy}
            aria-pressed={tab === x}
            onClick={() => {
              go(x);
              warn("");
              note("");
            }}
          >
            {x}
          </button>
        ))}
      </div>
      {msg && <p role="status">{msg}</p>}
      {error && <p role="alert">{error}</p>}
      {tab === "Settings" ? (
        <Settings tick={tick} call={call} busy={busy} />
      ) : tab === "Evidence" ? (
        d && (
          <div className="pair">
            <article>
              <h2>Data lineage</h2>
              <p>Simulated portfolio · {d.as_of}</p>
              <code>{d.snapshot}</code>
              <p>
                {d.counts?.loans} loans · {d.counts?.repayments} payment records
              </p>
              <p>
                {d.versions} imported versions · {d.published} published
              </p>
            </article>
            <article>
              <h2>Credit model</h2>
              {d.model ? (
                <>
                  <p>
                    {d.model.version} · {d.model.active ? "Active" : "Inactive"}
                  </p>
                  <p>
                    {pretty(d.model.selected)} · Test ROC AUC{" "}
                    {d.model.test.toFixed(3)}
                  </p>
                  <p>Research only. No lending decisions.</p>
                </>
              ) : (
                <p>Model unavailable</p>
              )}
            </article>
            {d.services && (
              <article>
                <h2>Service health</h2>
                <p>Database {d.services.database ? "online" : "unavailable"}</p>
                <p>Background worker {d.services.worker}</p>
                <p>
                  {d.services.heartbeat_seconds === null
                    ? "No heartbeat recorded"
                    : "Last heartbeat " +
                      d.services.heartbeat_seconds +
                      " seconds ago"}
                </p>
                <p>{count(d.reports_pending)} reports in progress</p>
                <p>
                  {d.services.free_mb === null
                    ? "Storage unavailable"
                    : count(d.services.free_mb) + " MB free"}
                </p>
                {!d.services.ready && (
                  <p role="alert">
                    Service needs attention. Refresh to check again.
                  </p>
                )}
              </article>
            )}
          </div>
        )
      ) : (
        <Batch
          key={tab}
          tab={tab}
          tick={tick}
          user={user}
          call={call}
          busy={busy}
        />
      )}
    </div>
  );
}
