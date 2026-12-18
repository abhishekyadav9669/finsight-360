import { createContext, useContext, useEffect, useRef, useState } from "react";
export const inr = (x: string | number, d = 0) =>
  Number(x).toLocaleString("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: d,
    minimumFractionDigits: d,
  });
export const count = (x: string | number) =>
  Number(x).toLocaleString("en-IN", { maximumFractionDigits: 2 });
export const pretty = (x: string) =>
  x.replaceAll("_", " ").replace(/^./, (s) => s.toUpperCase());
export const ChartSource = createContext("Simulation from entered terms");
export function Chart({
  title,
  data,
  options = {},
}: {
  title: string;
  data: object[];
  options?: object;
}) {
  const source = useContext(ChartSource);
  const ref = useRef<HTMLDivElement>(null);
  const [err, set] = useState(false);
  useEffect(() => {
    if (err || !ref.current) return;
    const box = ref.current;
    let active = true,
      clean = () => {};
    import("plotly.js-cartesian-dist-min")
      .then(({ default: p }) => {
        if (!active) return;
        const resize = new ResizeObserver(([entry]) => {
          const width = Math.floor(entry.contentRect.width);
          if (active && width > 0) p.relayout(box, { width }).catch(() => {});
        });
        clean = () => {
          resize.disconnect();
          p.purge(box);
        };
        return p
          .react(
            box,
            data,
            {
              autosize: true,
              height: 272,
              margin: { t: 15, l: 62, b: 46, r: 20 },
              colorway: ["#087d70", "#4676c0", "#d29243", "#8164a7", "#b85251"],
              font: { family: "system-ui", size: 11, color: "#42596c" },
              xaxis: { automargin: true, showgrid: false },
              yaxis: {
                automargin: true,
                gridcolor: "#e1ebef",
                zeroline: false,
              },
              legend: { orientation: "h", y: -0.2 },
              ...options,
            },
            { responsive: false, displayModeBar: false },
          )
          .then(() => {
            if (active) resize.observe(box);
          });
      })
      .catch(() => {
        if (active) set(true);
      });
    return () => {
      active = false;
      clean();
    };
  }, [data, options, err]);
  return (
    <article>
      <h2>{title}</h2>
      {err ? (
        <p role="alert">
          Chart unavailable.{" "}
          <button className="light" onClick={() => set(false)}>
            Retry chart
          </button>
        </p>
      ) : (
        <div
          ref={ref}
          style={{ height: 272, width: "100%", overflow: "hidden" }}
          role="img"
          aria-label={title}
        />
      )}
      <small className="chart-source">{source}</small>
    </article>
  );
}
export function useData<T>(url: string) {
  const [attempt, reload] = useState(0);
  const [state, set] = useState<{ data?: T; error?: string; url: string }>({
    url: "",
  });
  useEffect(() => {
    const ctrl = new AbortController();
    fetch("/api/v1/" + url, { signal: ctrl.signal })
      .then(async (r) => {
        const b = await r.json();
        if (!r.ok)
          throw Error(
            typeof b.detail === "string"
              ? b.detail
              : "Check the filters or sign in again.",
          );
        if (!ctrl.signal.aborted) set({ data: b.data, url });
      })
      .catch((e) => {
        if (!ctrl.signal.aborted) set({ error: e.message, url });
      });
    return () => ctrl.abort();
  }, [url, attempt]);
  function retry() {
    set({ url });
    reload((n) => n + 1);
  }
  return {
    ...(state.url === url ? state : { url, data: undefined, error: undefined }),
    retry,
  };
}
