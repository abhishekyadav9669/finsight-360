import { useEffect, useState, type FormEvent } from "react";
import { useData, Chart, ChartSource, pretty, count, inr } from "./Charts";
import "./reports.css";

type Props = { csrf: string };
type Answer = {
  title: string;
  answer: string;
  source: string;
  unit: string;
  calculation: string;
  limitations: string;
  as_of: string;
  context: {
    metric_id: string;
    period: string;
    snapshot: string;
    category: string;
    start: string;
    end: string;
  };
  rows: {
    group: string;
    start: string;
    end: string;
    value: string;
    n: string;
    d: string | null;
  }[];
};
type Option = { type: string; version: string; cutoff: string; title: string };
type Spec = {
  type: string;
  format: string;
  version: string;
  filters: { start?: string; end?: string; category?: string; source?: string };
};
type Job = {
  _id: string;
  spec: Spec;
  status: string;
  created: string;
  expires?: string;
  error?: string;
  sha256?: string;
  schedule?: string;
  attempts: number;
};
type Schedule = {
  _id: string;
  spec: Spec;
  enabled: boolean;
  cadence: string;
  clock: string;
  first: string;
  revision: number;
  next_run_at: string;
};
type Page<T> = { items: T[]; total: number };
const categories = ["education", "personal", "vehicle"];
const ist = (value: string) =>
  new Date(value).toLocaleString("en-IN", {
    timeZone: "Asia/Kolkata",
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  }) + " IST";
async function submit<T>(
  csrf: string,
  path: string,
  body: unknown,
  method = "POST",
): Promise<T> {
  const r = await fetch("/api/v1/" + path, {
    method,
    headers: { "X-CSRF-Token": csrf, "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const json = await r.json();
  if (!r.ok) throw Error(json.detail || "Unable to complete request.");
  return json.data;
}
function Category() {
  return (
    <>
      <option value="">All categories</option>
      {categories.map((x) => (
        <option key={x} value={x}>
          {pretty(x)}
        </option>
      ))}
    </>
  );
}
export function Assistant({ csrf }: Props) {
  const options = useData<{
    finance: boolean;
    enabled: boolean;
    questions: string[];
  }>("assistant/options");
  const [question, set] = useState("");
  const [period, range] = useState("year");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [category, choose] = useState("");
  const [data, show] = useState<Answer>();
  const [message, say] = useState("");
  const [busy, wait] = useState(false);
  const [previous, remember] = useState<
    Pick<Answer["context"], "snapshot" | "metric_id"> & { title: string }
  >();
  function reset() {
    remember(undefined);
    show(undefined);
    choose("");
    range("year");
    setStart("");
    setEnd("");
    say("");
    set("");
  }
  async function run(text: string) {
    if (!text.trim() || busy) return;
    wait(true);
    show(undefined);
    say("");
    set(text);
    try {
      const result = await submit<Answer>(csrf, "assistant/ask", {
        question: text,
        context: {
          period,
          category,
          start: period === "custom" ? start || null : null,
          end: period === "custom" ? end || null : null,
          previous: previous && {
            metric_id: previous.metric_id,
            snapshot: previous.snapshot,
          },
        },
      });
      const ctx = result.context;
      range(ctx.period);
      if (ctx.period === "custom") {
        setStart(ctx.start);
        setEnd(ctx.end);
      }
      choose(ctx.category);
      remember({
        title: result.title,
        metric_id: ctx.metric_id,
        snapshot: ctx.snapshot,
      });
      show(result);
    } catch (e) {
      say((e as Error).message);
    } finally {
      wait(false);
    }
  }
  if (!options.data)
    return <p>{options.error || "Checking approved metrics…"}</p>;
  if (!options.data.enabled)
    return (
      <article>
        <h2>Data assistant paused</h2>
        <p>
          An administrator has disabled local answers. Other dashboards remain
          available.
        </p>
      </article>
    );
  return (
    <div className="workspace reports">
      <div className="version">
        <h1>Data assistant</h1>
        <span className="source">Local · Read only</span>
      </div>
      <p>
        Ask about one approved metric in English or Hinglish. You can also type
        a date range, for example “Loans issued from 2026-10-01 to 2026-10-31”.
      </p>
      <article>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            run(question);
          }}
        >
          <div className="filter">
            <label>
              Analysis period
              <select
                disabled={busy}
                value={period}
                onChange={(e) => {
                  range(e.target.value);
                  show(undefined);
                }}
              >
                <option value="year">Last 365 days</option>
                <option value="last month">Last complete month</option>
                <option value="full">Full history</option>
                <option value="custom">Custom dates</option>
              </select>
            </label>
            {period === "custom" && (
              <>
                <label>
                  Start date
                  <input
                    type="date"
                    disabled={busy}
                    value={start}
                    onChange={(e) => {
                      setStart(e.target.value);
                      show(undefined);
                    }}
                  />
                </label>
                <label>
                  End date
                  <input
                    type="date"
                    disabled={busy}
                    min={start || undefined}
                    value={end}
                    onChange={(e) => {
                      setEnd(e.target.value);
                      show(undefined);
                    }}
                  />
                </label>
              </>
            )}
            {options.data.finance && (
              <label>
                Loan category
                <select
                  disabled={busy}
                  value={category}
                  onChange={(e) => {
                    choose(e.target.value);
                    show(undefined);
                  }}
                >
                  <Category />
                </select>
              </label>
            )}
          </div>
          <div className="filter">
            <label>
              Question
              <input
                disabled={busy}
                required
                maxLength={2000}
                value={question}
                onChange={(e) => {
                  set(e.target.value);
                  show(undefined);
                }}
                placeholder={
                  options.data.finance
                    ? "Pichle mahine overdue kitna tha?"
                    : "Why is conversion lower?"
                }
              />
            </label>
            <button disabled={busy}>
              {busy ? "Calculating…" : "Ask assistant"}
            </button>
          </div>
        </form>
        <div className="actions chips">
          {options.data.questions.slice(0, 5).map((q) => (
            <button
              key={q}
              className="light"
              disabled={busy}
              onClick={() => run(q)}
            >
              {q}
            </button>
          ))}
        </div>
        {options.data.questions.length > 5 && (
          <details>
            <summary>More questions</summary>
            <div className="actions chips">
              {options.data.questions.slice(5).map((q) => (
                <button
                  key={q}
                  className="light"
                  disabled={busy}
                  onClick={() => run(q)}
                >
                  {q}
                </button>
              ))}
            </div>
          </details>
        )}
        {previous && (
          <div className="followups">
            <strong>Follow up on {previous.title}</strong>
            <div className="actions chips">
              {[
                ...(period !== "last month" ? ["Aur pichle mahine?"] : []),
                ...(period !== "year" ? ["Last 365 days"] : []),
                ...(period !== "full" ? ["Full history"] : []),
                ...(previous.metric_id !== "W01"
                  ? [category ? "All categories" : "Category wise"]
                  : []),
              ].map((q) => (
                <button
                  key={q}
                  className="light"
                  disabled={busy}
                  onClick={() => run(q)}
                >
                  {q}
                </button>
              ))}
              <button
                type="button"
                className="light"
                disabled={busy}
                onClick={reset}
              >
                New question
              </button>
            </div>
            <small>
              Only the last metric and filters carry over while this tab is
              open.
            </small>
          </div>
        )}
        {message && <p role="alert">{message}</p>}
      </article>
      {data && (
        <>
          <article className="answer" role="status">
            <small>
              {data.source} · {data.context.metric_id} ·{" "}
              {data.context.category || "All categories"} · {data.context.start}{" "}
              to {data.context.end}
            </small>
            <h2>{data.answer}</h2>
            <p>{data.calculation}</p>
          </article>
          {data.rows.length > 0 && (
            <div className="pair">
              <ChartSource.Provider
                value={data.source + " · Synthetic · " + data.context.metric_id}
              >
                <Chart
                  title={data.title + " (" + data.unit + ")"}
                  data={[
                    {
                      x: data.rows.map((r) => r.group),
                      y: data.rows.map((r) => Number(r.value)),
                      type: "bar",
                      marker: { color: ["#087d70", "#4676c0", "#d29243"] },
                    },
                  ]}
                />
              </ChartSource.Provider>
              <article>
                <h2>Calculation details</h2>
                {data.rows.map((r) => (
                  <div className="calc" key={r.group}>
                    <b>
                      {r.group} ·{" "}
                      {data.unit === "INR"
                        ? inr(r.value, 2)
                        : count(r.value) + (data.unit === "%" ? "%" : "")}
                    </b>
                    <p>
                      {r.start} to {r.end}
                    </p>
                    {r.d !== null && (
                      <span>
                        {count(r.n)} ÷ {count(r.d)}
                        {data.unit === "%" ? " × 100" : ""}
                      </span>
                    )}
                  </div>
                ))}
              </article>
            </div>
          )}
          <article>
            <h2>Source and limitations</h2>
            <p>{data.limitations}</p>
            <small>
              Through {data.as_of} · Snapshot {data.context.snapshot}
            </small>
          </article>
        </>
      )}
    </div>
  );
}

function Times({ date, item }: { date: string; item?: Schedule }) {
  return (
    <div className="filter">
      <label>
        Frequency
        <select name="cadence" defaultValue={item?.cadence || "weekly"}>
          {["daily", "weekly", "monthly"].map((k) => (
            <option key={k} value={k}>
              {pretty(k)}
            </option>
          ))}
        </select>
      </label>
      <label>
        Start date
        <input
          name="first"
          required
          type="date"
          defaultValue={item?.first || date}
        />
      </label>
      <label>
        Time in India
        <input
          name="clock"
          required
          type="time"
          defaultValue={item?.clock || "09:00"}
        />
      </label>
    </div>
  );
}
const describe = (s: Spec) =>
  [
    pretty(s.type),
    s.format.toUpperCase(),
    s.filters.start && s.filters.start + " to " + s.filters.end,
    s.filters.category,
    s.filters.source !== "all" ? s.filters.source : "",
  ]
    .filter(Boolean)
    .join(" · ");
function Pager({
  page,
  change,
  total,
}: {
  page: number;
  change: (v: number) => void;
  total: number;
}) {
  return (
    <div className="version">
      <button
        className="light"
        disabled={page === 1}
        onClick={() => change(page - 1)}
      >
        Previous
      </button>
      <span>
        Page {page} · {total} records
      </span>
      <button
        className="light"
        disabled={page * 10 >= total}
        onClick={() => change(page + 1)}
      >
        Next
      </button>
    </div>
  );
}
export default function Reports({ csrf }: Props) {
  const [tab, select] = useState("Create");
  const [page, move] = useState(1);
  const [tick, refresh] = useState(0);
  const [type, choose] = useState("");
  const [mode, setMode] = useState("once");
  const [busy, wait] = useState(false);
  const [msg, say] = useState("");
  const [error, warn] = useState("");
  const [edit, setEdit] = useState("");
  const [requestId, resetId] = useState(() => crypto.randomUUID());
  const catalog = useData<{
    types: Option[];
    today: string;
    report_days: number;
  }>("reports/catalog");
  const url = tab === "Schedules" ? "reports/schedules" : "reports";
  const history = useData<Page<Job> | Page<Schedule>>(
    url + "?page=" + page + "&v=" + tick,
  );
  const jobs =
    tab === "History" ? (history.data?.items as Job[] | undefined) : undefined;
  const schedules =
    tab === "Schedules"
      ? (history.data?.items as Schedule[] | undefined)
      : undefined;
  const polling = jobs?.some((j) =>
    ["queued", "generating"].includes(j.status),
  );
  useEffect(() => {
    if (!polling) return;
    const timer = setTimeout(() => refresh((t) => t + 1), 1700);
    return () => clearTimeout(timer);
  }, [polling, tick]);
  function go(t: string) {
    select(t);
    move(1);
    warn("");
    say("");
    setEdit("");
    refresh((n) => n + 1);
  }
  async function send(
    path: string,
    body: unknown,
    method: string,
    target: string,
    message: string,
  ) {
    if (busy) return;
    wait(true);
    warn("");
    say("");
    try {
      await submit(csrf, path, body, method);
      go(target);
      say(message);
      resetId(crypto.randomUUID());
    } catch (e) {
      warn((e as Error).message);
    } finally {
      wait(false);
    }
  }
  if (!catalog.data)
    return <p>{catalog.error || "Loading available reports…"}</p>;
  const source =
    catalog.data.types.find((k) => k.type === type) || catalog.data.types[0];
  if (!source) return <p>No report sources available.</p>;
  const dates = !["credit", "competitor"].includes(source.type);
  const scheduled = mode === "repeat";
  function create(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = Object.fromEntries(new FormData(e.currentTarget));
    const spec = {
      type: source.type,
      version: source.version,
      format: f.format,
      filters: {
        start: f.start,
        end: f.end,
        category: f.category,
        source: f.source,
      },
    };
    if (scheduled)
      send(
        "reports/schedules",
        { ...spec, first: f.first, clock: f.clock, cadence: f.cadence },
        "POST",
        "Schedules",
        "Schedule saved. The local worker runs while FinSight is open.",
      );
    else
      send(
        "reports",
        { ...spec, request_id: requestId },
        "POST",
        "History",
        "Report queued. This list refreshes while the worker runs.",
      );
  }
  function change(s: Schedule, patch: object) {
    send(
      "reports/schedules/" + s._id,
      {
        revision: s.revision,
        enabled: s.enabled,
        first: s.first,
        cadence: s.cadence,
        clock: s.clock,
        ...patch,
      },
      "PATCH",
      "Schedules",
      "Schedule updated.",
    );
  }
  return (
    <div className="workspace reports">
      <div className="version">
        <h1>Report center</h1>
        <span className="source">
          Private downloads · {catalog.data.report_days}{" "}
          {catalog.data.report_days === 1 ? "day" : "days"} for new files
        </span>
      </div>
      <div className="switches">
        {["Create", "History", "Schedules"].map((t) => (
          <button key={t} aria-pressed={tab === t} onClick={() => go(t)}>
            {t}
          </button>
        ))}
      </div>
      {msg && <p role="status">{msg}</p>}
      {(error || history.error) && <p role="alert">{error || history.error}</p>}
      {tab === "Create" ? (
        <form onSubmit={create} onChange={() => resetId(crypto.randomUUID())}>
          <article>
            <h2>Choose a report</h2>
            <div className="filter">
              <label>
                Report type
                <select
                  value={source.type}
                  onChange={(e) => choose(e.target.value)}
                >
                  {catalog.data.types.map((s) => (
                    <option key={s.type} value={s.type}>
                      {s.title}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                File format
                <select name="format">
                  <option value="pdf">PDF</option>
                  <option value="xlsx">Excel workbook</option>
                  <option value="csv">CSV</option>
                </select>
              </label>
            </div>
            <p>
              Current snapshot · {source.version.slice(0, 12)} · {source.cutoff}
            </p>
            {dates && (
              <div className="filter" key={source.type}>
                <label>
                  From
                  <input
                    type="date"
                    required
                    name="start"
                    min="2024-12-02"
                    max={source.cutoff}
                    defaultValue="2025-12-02"
                  />
                </label>
                <label>
                  Through
                  <input
                    type="date"
                    required
                    name="end"
                    min="2024-12-02"
                    max={source.cutoff}
                    defaultValue={source.cutoff}
                  />
                </label>
                {source.type === "marketing" ? (
                  <label>
                    Channel
                    <select name="source">
                      {["all", "search", "social", "email"].map((k) => (
                        <option key={k} value={k}>
                          {pretty(k)}
                        </option>
                      ))}
                    </select>
                  </label>
                ) : (
                  source.type !== "quality" && (
                    <label>
                      Category
                      <select name="category">
                        <Category />
                      </select>
                    </label>
                  )
                )}
              </div>
            )}
          </article>
          <article>
            <h2>Delivery</h2>
            <div className="actions">
              {["once", "repeat"].map((m) => (
                <button
                  type="button"
                  key={m}
                  className={mode === m ? "" : "light"}
                  onClick={() => setMode(m)}
                >
                  {m === "once" ? "Run once" : "Repeat on schedule"}
                </button>
              ))}
            </div>
            {scheduled && (
              <>
                <Times date={catalog.data.today} />
                <p>
                  Schedules use the selected snapshot and fixed dates. If the
                  source changes, create a new schedule. The local worker
                  catches up once after downtime.
                </p>
              </>
            )}
            <p>Your report will appear in History. No email is sent.</p>
            <button disabled={busy}>
              {scheduled ? "Save schedule" : "Generate report"}
            </button>
          </article>
        </form>
      ) : (
        <>
          <div className="version">
            <h2>{tab === "History" ? "Your reports" : "India time · IST"}</h2>
            <button className="light" onClick={() => refresh((n) => n + 1)}>
              Refresh
            </button>
          </div>
          {!history.data && !history.error && <p>Checking status…</p>}
          {history.data && !history.data.items.length && (
            <article>No records on this page.</article>
          )}
          {jobs?.map((j) => (
            <article key={j._id}>
              <div className="version">
                <b>{describe(j.spec)}</b>
                <span className="source">{pretty(j.status)}</span>
              </div>
              <p>
                {ist(j.created)} · {j.schedule ? "Scheduled" : "One time"} ·{" "}
                {j.attempts} attempts
              </p>
              {j.error && <p role="alert">{j.error}</p>}
              {j.status === "ready" && (
                <>
                  <a href={"/api/v1/reports/" + j._id + "/download"}>
                    Download {j.spec.format.toUpperCase()}
                  </a>
                  <p>Expires {ist(j.expires!)}</p>
                  <details>
                    <summary>Verify file</summary>
                    <small>SHA-256 · {j.sha256}</small>
                  </details>
                  <button
                    type="button"
                    className="light"
                    disabled={busy}
                    onClick={() => {
                      if (
                        window.confirm(
                          "Delete this stored report file permanently? History, schedules and any downloaded copies will remain.",
                        )
                      ) {
                        void send(
                          "reports/" + j._id + "/file",
                          undefined,
                          "DELETE",
                          "History",
                          "Report file deleted.",
                        );
                      }
                    }}
                  >
                    Delete file
                  </button>
                </>
              )}
              {j.status === "deleted" && (
                <p>
                  The stored file was deleted. Generate a new report if you need
                  another copy.
                </p>
              )}
              {j.status === "expired" && (
                <p>
                  This file has expired. Generate a new report to download it
                  again.
                </p>
              )}
              {["failed", "cancelled", "queued", "generating"].includes(
                j.status,
              ) && (
                <button
                  className="light"
                  disabled={busy}
                  onClick={() =>
                    send(
                      "reports/" +
                        j._id +
                        "/" +
                        (["failed", "cancelled"].includes(j.status)
                          ? "retry"
                          : "cancel"),
                      undefined,
                      "POST",
                      "History",
                      "Report status updated.",
                    )
                  }
                >
                  {["failed", "cancelled"].includes(j.status)
                    ? "Retry"
                    : "Cancel job"}
                </button>
              )}
            </article>
          ))}
          {schedules?.map((s) => (
            <article key={s._id}>
              <div className="version">
                <b>{describe(s.spec)}</b>
                <span className="source">
                  {s.enabled ? "Enabled" : "Paused"}
                </span>
              </div>
              <p>
                {pretty(s.cadence)} · {s.clock} IST{" "}
                {s.enabled ? " · Next run " + ist(s.next_run_at) : ""}
              </p>
              {edit === s._id ? (
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    change(
                      s,
                      Object.fromEntries(new FormData(e.currentTarget)),
                    );
                  }}
                >
                  <Times item={s} date={s.first} />
                  <div className="actions">
                    <button disabled={busy}>Save changes</button>
                    <button
                      type="button"
                      className="light"
                      onClick={() => setEdit("")}
                    >
                      Cancel
                    </button>
                  </div>
                </form>
              ) : (
                <div className="actions">
                  <button className="light" onClick={() => setEdit(s._id)}>
                    Edit timing
                  </button>
                  <button
                    className="light"
                    disabled={busy}
                    onClick={() => change(s, { enabled: !s.enabled })}
                  >
                    {s.enabled ? "Pause" : "Resume"}
                  </button>
                  <button
                    className="light"
                    disabled={busy}
                    onClick={() => {
                      if (
                        window.confirm(
                          "Stop this schedule? Existing downloads are retained.",
                        )
                      )
                        send(
                          "reports/schedules/" +
                            s._id +
                            "?revision=" +
                            s.revision,
                          undefined,
                          "DELETE",
                          "Schedules",
                          "Schedule retired.",
                        );
                    }}
                  >
                    Retire
                  </button>
                </div>
              )}
            </article>
          ))}
          {history.data && (history.data.total > 10 || page > 1) && (
            <Pager page={page} change={move} total={history.data.total} />
          )}
        </>
      )}
    </div>
  );
}
