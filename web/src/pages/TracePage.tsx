import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ApiError, getChart, getSuite, getTrace, type TraceCheck } from "../api";
import { countPhrases, formatWhen, verdictLabel, verdictTone } from "../format";
import { Mark } from "../mark";
import { Swimlane } from "../Swimlane";

export function TracePage() {
  const { id = "" } = useParams();
  const [query, setQuery] = useState("");
  const trace = useQuery({
    queryKey: ["trace", id],
    queryFn: () => getTrace(id),
    enabled: id.length > 0,
    refetchInterval: (result) => {
      const status = result.state.data?.status;
      return status === "queued" || status === "running" ? 2000 : false;
    },
  });
  const chart = useQuery({
    queryKey: ["chart", id],
    queryFn: () => getChart(id),
    enabled: trace.data?.status === "done",
  });
  const suite = useQuery({ queryKey: ["suite"], queryFn: getSuite });
  const cases = useMemo(() => {
    const rows = suite.data?.cases ?? [];
    const needle = query.trim().toLowerCase();
    if (!needle) {
      return rows;
    }
    return rows.filter(
      (row) =>
        row.article.toLowerCase().includes(needle) || row.phrase.toLowerCase().includes(needle),
    );
  }, [suite.data, query]);

  const document = trace.data;
  const tone = verdictTone(document?.verdict ?? null);
  const counts = countPhrases(document?.counts);

  return (
    <div className="flex min-h-screen flex-col text-ink">
      <header className="flex h-auto min-h-[52px] flex-wrap items-center gap-4 border-b border-line px-4">
        <Link to="/" aria-label="cito home" className="flex text-ink">
          <Mark className="h-5 w-5" />
        </Link>
        <p className="m-0 text-quiet">
          Traces <span className="text-line-strong">/</span>{" "}
          <span className="text-ink">{document?.article ?? id}</span>
        </p>
        <div className="ml-auto flex items-center gap-2">
          <label htmlFor="search" className="sr-only">
            Search traces
          </label>
          <input
            id="search"
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Search traces"
            className="box-border h-8 w-40 rounded-md border border-line-strong bg-paper px-2.5 text-[13px] text-ink sm:w-60"
          />
          <Link
            to="/#trace"
            className="flex h-8 items-center rounded-md bg-light px-3 font-medium text-canvas no-underline"
          >
            New trace
          </Link>
        </div>
      </header>
      <div className="flex min-h-0 flex-1 flex-wrap">
        <nav
          aria-label="Traces"
          className="box-border flex w-full flex-col gap-0.5 border-b border-line bg-paper p-4 sm:w-[232px] sm:border-r sm:border-b-0"
        >
          <p className="m-0 mb-1.5 px-2 text-xs text-quiet">Known cases</p>
          {suite.isLoading ? <p className="px-2 text-sm text-muted">Loading cases…</p> : null}
          {suite.isError ? <p className="px-2 text-sm text-muted">Cases could not be loaded.</p> : null}
          {cases.length === 0 && !suite.isLoading ? (
            <p className="px-2 text-sm text-muted">No cases match.</p>
          ) : null}
          {cases.map((row) => (
            <Link
              key={row.id}
              to={`/traces/${row.trace_id}`}
              className={`flex items-center gap-2.5 rounded-md px-2 py-1.5 no-underline ${
                row.trace_id === id ? "border border-line bg-canvas" : "text-quiet"
              }`}
            >
              <Dot verdict={row.actual} />
              <span className="truncate">{row.article}</span>
              <span className="ml-auto text-xs text-quiet">{shortStatus(row.actual)}</span>
            </Link>
          ))}
          <div className="mt-4 flex flex-col gap-1.5 border-t border-line px-2 pt-3">
            <Link to="/suite" className="text-muted no-underline">
              Test suite
            </Link>
            <p className="m-0 font-mono text-xs text-quiet">graph: 1 Relate file</p>
          </div>
        </nav>
        <main className="flex min-w-0 flex-1 flex-col gap-6 overflow-x-hidden px-4 py-8 sm:px-10">
          {trace.isLoading ? <p className="text-muted">Loading the trace…</p> : null}
          {trace.error ? (
            <p role="alert" className="text-muted">
              {trace.error instanceof ApiError && trace.error.status === 404
                ? "This trace is not in the graph."
                : "The trace could not be loaded."}
            </p>
          ) : null}
          {document && (document.status === "queued" || document.status === "running") ? (
            <section aria-live="polite" className="flex flex-col gap-2">
              <p className="m-0 font-medium">
                {document.status === "queued" ? "Queued" : "Tracing"}
                {document.step ? ` · ${document.step}` : ""}
              </p>
              <div className="h-1.5 w-full max-w-md overflow-hidden rounded-full bg-paper">
                <div
                  className="h-full bg-accent"
                  style={{ width: `${Math.max(4, document.progress ?? 0)}%` }}
                />
              </div>
            </section>
          ) : null}
          {document?.status === "error" ? (
            <p role="alert" className="text-accent">
              {document.error || "The trace failed."}
            </p>
          ) : null}
          {document?.status === "done" ? (
            <>
              <div className="flex flex-wrap items-end justify-between gap-4">
                <div className="flex flex-col gap-2">
                  <p className="m-0 font-mono text-[13px] text-quiet">
                    {document.article
                      ? `en.wikipedia.org/wiki/${document.article.replaceAll(" ", "_")}`
                      : "Article unknown"}
                    {document.fetched_at ? ` · fetched ${document.fetched_at}` : ""}
                  </p>
                  <h1 className="m-0 font-serif text-4xl font-medium tracking-tight">
                    “{document.phrase ?? "unknown"}”
                  </h1>
                </div>
                <div className="flex gap-2">
                  <a
                    className="flex h-8 items-center rounded-md border border-line-strong px-3 text-[13px] no-underline"
                    href={`/api/traces/${encodeURIComponent(id)}/export.json`}
                  >
                    Export JSON
                  </a>
                  <a
                    className="flex h-8 items-center rounded-md border border-line-strong px-3 text-[13px] no-underline"
                    href="/api/store"
                  >
                    Download graph file
                  </a>
                </div>
              </div>
              <div
                className={`flex flex-wrap items-center gap-x-6 gap-y-2 rounded-lg border px-4 py-3.5 ${
                  tone === "ok"
                    ? "border-[#1E7A5C] bg-ok-soft"
                    : tone === "accent"
                      ? "border-[#4A2418] bg-accent-soft"
                      : "border-line bg-paper"
                }`}
              >
                <span className={`inline-flex items-center gap-2 font-semibold ${tone === "ok" ? "text-ok" : tone === "accent" ? "text-accent" : "text-ink"}`}>
                  <Mark className="h-4 w-4" />
                  {verdictLabel(document.verdict)}
                </span>
                {counts.map((phrase) => (
                  <span key={phrase} className="text-muted">
                    {phrase}
                  </span>
                ))}
              </div>
              {chart.isLoading ? <p className="text-muted">Loading the chart…</p> : null}
              {chart.isError ? <p className="text-muted">The chart could not be loaded.</p> : null}
              {chart.data ? <Swimlane chart={chart.data} /> : null}
              <div className="flex flex-wrap items-start gap-8">
                <div className="flex min-w-0 flex-1 basis-full flex-col gap-5 xl:basis-[520px]">
                  <h2 className="m-0 text-base font-semibold">Timeline</h2>
                  {document.timeline.length === 0 ? (
                    <p className="m-0 text-muted">No timeline events.</p>
                  ) : (
                    <ol aria-label="Timeline" className="m-0 flex min-w-0 list-none flex-col p-0">
                      {document.timeline.map((event, index) => (
                        <li key={`${event.kind}-${event.when}-${index}`} className="flex min-w-0 gap-4">
                          <span
                            className={`mt-1.5 h-2.5 w-2.5 shrink-0 rounded-full ${
                              event.kind === "debunk"
                                ? "bg-ok"
                                : event.kind === "added"
                                  ? "bg-accent"
                                  : "border border-quiet bg-canvas"
                            }`}
                          />
                          <div className="flex min-w-0 flex-1 flex-col gap-1 pb-5">
                            <p className="m-0 break-words font-medium">{event.label}</p>
                            <p className="m-0 break-all font-mono text-xs text-quiet">
                              {formatWhen(event.when)}
                              {event.revid ? ` · rev ${event.revid}` : ""}
                              {event.url ? ` · ${event.url}` : ""}
                            </p>
                          </div>
                        </li>
                      ))}
                    </ol>
                  )}
                  {document.diff ? (
                    <div className="overflow-hidden rounded-lg border border-line">
                      <div className="flex min-h-9 flex-wrap items-center justify-between gap-2 border-b border-line bg-paper px-3.5 py-2 font-mono text-xs text-quiet">
                        <span className="min-w-0 break-all">
                          diff · {document.diff.revid ? `rev ${document.diff.revid}` : "revision unknown"} ·{" "}
                          {formatWhen(document.diff.ts)}
                        </span>
                        {document.diff.no_ref ? <span>no &lt;ref&gt; in this edit</span> : null}
                      </div>
                      <div className="font-mono text-[13px] leading-7">
                        {document.diff.before ? (
                          <p className="m-0 px-3.5 py-1.5 text-quiet">{document.diff.before}</p>
                        ) : null}
                        <p className="m-0 break-words bg-ok-soft px-3.5 py-1.5 text-ok">
                          {document.diff.sentence ?? "The added sentence is unknown."}
                        </p>
                        {document.diff.after ? (
                          <p className="m-0 px-3.5 py-1.5 text-quiet">{document.diff.after}</p>
                        ) : null}
                      </div>
                    </div>
                  ) : (
                    <p className="m-0 text-muted">No first-edit text is stored for this claim.</p>
                  )}
                </div>
                <aside aria-label="Checks" className="flex min-w-0 flex-1 basis-80 flex-col gap-4">
                  <h2 className="m-0 text-base font-semibold">Checks</h2>
                  {document.checks.length === 0 ? (
                    <p className="m-0 text-muted">No checks.</p>
                  ) : (
                    document.checks.map((check) => <CheckRow key={check.id} check={check} />)
                  )}
                  <p className="m-0 rounded-lg bg-paper p-4 text-[13px] leading-relaxed text-muted">
                    Suspected, not proven. Timing shows when a citation was attached. It does not
                    show that the source copied Wikipedia.
                    {document.reasons.length ? ` Reasons: ${document.reasons.join(", ")}.` : ""}
                  </p>
                </aside>
              </div>
            </>
          ) : null}
        </main>
      </div>
    </div>
  );
}

function CheckRow({ check }: { check: TraceCheck }) {
  const mark = check.state === "yes" ? "✓" : check.state === "no" ? "✕" : "?";
  const color = check.state === "yes" ? "text-ok" : check.state === "no" ? "text-accent" : "text-muted";
  return (
    <div className="flex gap-2.5">
      <span className={`font-mono ${color}`}>{mark}</span>
      <span>
        {check.detail}
      </span>
    </div>
  );
}

function Dot({ verdict }: { verdict: string | null }) {
  const tone = verdictTone(verdict);
  const color = tone === "accent" ? "bg-accent" : tone === "ok" ? "bg-ok" : "border border-quiet bg-canvas";
  return <span className={`h-2 w-2 shrink-0 rounded-full ${color}`} />;
}

function shortStatus(verdict: string | null): string {
  if (verdict === "LOOP_SUSPECTED") {
    return "loop";
  }
  if (verdict === "CLEAN") {
    return "clean";
  }
  if (verdict === "ECHO_NO_LOOP") {
    return "echo";
  }
  if (verdict === "UNCHECKABLE") {
    return "uncheckable";
  }
  if (verdict === "INCONCLUSIVE") {
    return "inconclusive";
  }
  return "not run";
}
