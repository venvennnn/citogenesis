import { useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ApiError, createTrace, getTrace } from "../api";
import { formatWhen, verdictLabel, verdictTone } from "../format";
import { Mark } from "../mark";

const COMMAND = 'cito trace Coati "Brazilian aardvark"';

export function Landing() {
  const navigate = useNavigate();
  const [article, setArticle] = useState("Coati");
  const [phrase, setPhrase] = useState("Brazilian aardvark");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [copied, setCopied] = useState(false);
  const preview = useQuery({
    queryKey: ["trace", "coati"],
    queryFn: () => getTrace("coati"),
    retry: false,
  });

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setPending(true);
    try {
      const id = await createTrace(article.trim(), phrase.trim());
      navigate(`/traces/${id}`);
    } catch (exc) {
      setError(exc instanceof ApiError ? exc.message : "The trace could not be started");
    } finally {
      setPending(false);
    }
  }

  async function copyCommand() {
    await navigator.clipboard.writeText(COMMAND);
    setCopied(true);
  }

  return (
    <div className="min-h-screen bg-white text-ink">
      <header className="border-b border-line">
        <div className="mx-auto flex min-h-16 max-w-[1120px] flex-wrap items-center justify-between gap-4 px-4 py-3 sm:px-6">
          <Link to="/" className="flex items-center gap-2.5 text-base font-semibold no-underline">
            <Mark />
            cito
          </Link>
          <nav aria-label="Main" className="flex items-center gap-5 text-sm">
            <a href="#method" className="text-muted no-underline">
              Method
            </a>
            <Link to="/suite" className="text-muted no-underline">
              Test suite
            </Link>
            <a
              href="https://github.com/venvennnn/citogenesis"
              className="text-muted no-underline"
            >
              GitHub
            </a>
            <a
              href="#trace"
              className="flex h-8 items-center rounded-md bg-ink px-3 font-medium text-white no-underline"
            >
              Trace a claim
            </a>
          </nav>
        </div>
      </header>
      <main className="mx-auto max-w-[1120px] px-6">
        <section className="flex flex-col items-start gap-7 py-16 sm:py-24">
          <a
            href="https://relatedb.ai"
            className="flex h-7 items-center rounded-full border border-line-strong px-3 text-[13px] text-muted no-underline"
          >
            Built on Relate by Neo4j
          </a>
          <h1 className="m-0 max-w-[900px] text-5xl font-semibold leading-none tracking-tight sm:text-7xl">
            Find the facts that <span className="text-quiet">cite themselves.</span>
          </h1>
          <p className="m-0 max-w-[640px] text-lg leading-relaxed text-muted">
            cito reads a Wikipedia article’s edit history and the publication dates of its sources,
            then shows when a claim’s cited proof was printed after the claim itself.
          </p>
          <form id="trace" onSubmit={onSubmit} className="flex w-full max-w-3xl flex-col gap-3">
            <div className="flex flex-col gap-3 sm:flex-row">
              <label className="flex flex-1 flex-col gap-1 text-xs text-muted">
                Article
                <input
                  value={article}
                  onChange={(event) => setArticle(event.target.value)}
                  required
                  minLength={1}
                  className="h-11 rounded-lg border border-line-strong px-3 text-sm text-ink"
                />
              </label>
              <label className="flex flex-[2] flex-col gap-1 text-xs text-muted">
                Phrase
                <input
                  value={phrase}
                  onChange={(event) => setPhrase(event.target.value)}
                  required
                  minLength={3}
                  maxLength={200}
                  className="h-11 rounded-lg border border-line-strong px-3 text-sm text-ink"
                />
              </label>
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <button
                type="submit"
                disabled={pending}
                className="flex h-11 items-center rounded-lg bg-ink px-4 font-medium text-white disabled:opacity-60"
              >
                {pending ? "Starting…" : "Trace a claim"}
              </button>
              <div className="flex h-11 items-center gap-3 rounded-lg border border-line-strong px-3 font-mono text-sm text-muted">
                <span>
                  <span className="text-quiet">$ </span>
                  {COMMAND}
                </span>
                <button type="button" aria-label="Copy command" onClick={() => void copyCommand()}>
                  {copied ? "Copied" : "Copy"}
                </button>
              </div>
            </div>
            {error ? (
              <p role="alert" className="m-0 text-sm text-accent">
                {error}
              </p>
            ) : null}
          </form>
        </section>
        <Preview
          loading={preview.isLoading}
          error={preview.error}
          trace={preview.data}
        />
        <section
          id="method"
          className="grid gap-8 border-b border-line py-16 md:grid-cols-3 md:gap-0"
        >
          <Method step="t0" title="When did it first appear?" body="A search over the revision list finds the edit that added the phrase, and whether that sentence carried a citation." />
          <Method step="t1" title="When was the source published?" body="Each cited page is dated from its own metadata, the citation template, or an earliest Wayback capture recorded as an upper bound." border />
          <Method step="t2" title="Does the timing loop?" body="Relate compares the dates. If the claim arrived unsourced, the source is newer, and that source is cited later, the claim is flagged as a suspected loop." accent border />
        </section>
      </main>
    </div>
  );
}

function Method({
  step,
  title,
  body,
  border,
  accent,
}: {
  step: string;
  title: string;
  body: string;
  border?: boolean;
  accent?: boolean;
}) {
  return (
    <div className={`flex flex-col gap-3 ${border ? "md:border-l md:border-line md:px-8" : "md:pr-8"}`}>
      <p className={`m-0 font-mono text-[13px] ${accent ? "text-accent" : "text-quiet"}`}>{step}</p>
      <p className="m-0 text-lg font-medium">{title}</p>
      <p className="m-0 text-[15px] leading-relaxed text-muted">{body}</p>
    </div>
  );
}

function Preview({
  loading,
  error,
  trace,
}: {
  loading: boolean;
  error: unknown;
  trace: Awaited<ReturnType<typeof getTrace>> | undefined;
}) {
  return (
    <section aria-label="Product preview" className="overflow-hidden rounded-xl border border-line-strong bg-paper">
      <div className="flex h-10 items-center border-b border-line px-4 font-mono text-[13px] text-quiet">
        cito / traces / <span className="text-ink">&nbsp;coati</span>
      </div>
      <div className="bg-white p-6 sm:p-8">
        {loading ? <p className="m-0 text-muted">Loading the Coati trace from the graph…</p> : null}
        {error ? (
          <p className="m-0 text-muted">
            {error instanceof ApiError && error.status === 404
              ? "The Coati trace is not in this graph yet."
              : "The Coati trace could not be loaded."}
          </p>
        ) : null}
        {trace && trace.status === "done" ? (
          <div className="flex flex-col gap-4">
            <p className="m-0 font-mono text-[13px] text-quiet">
              {trace.article ? `en.wikipedia.org/wiki/${trace.article.replaceAll(" ", "_")}` : "Article unknown"}
            </p>
            <p className="m-0 text-2xl font-medium tracking-tight">“{trace.phrase ?? "unknown"}”</p>
            <p className="m-0 text-sm">
              <span className={verdictTone(trace.verdict) === "ok" ? "font-medium text-ok" : verdictTone(trace.verdict) === "accent" ? "font-medium text-accent" : "text-muted"}>
                {verdictLabel(trace.verdict)}
              </span>
              {trace.reasons.length ? (
                <span className="text-quiet"> · {trace.reasons.join(", ")}</span>
              ) : null}
            </p>
            <ol className="m-0 list-none rounded-lg border border-line p-0 font-mono text-[13px]">
              {trace.timeline.slice(0, 4).map((event, index) => (
                <li key={`${event.kind}-${event.when}-${index}`} className="flex gap-4 border-b border-line px-3 py-2.5 last:border-b-0">
                  <span className="w-28 text-muted">{formatWhen(event.when)}</span>
                  <span>{event.label}</span>
                </li>
              ))}
              {trace.timeline.length === 0 ? (
                <li className="px-3 py-2.5 text-muted">No timeline events in the graph.</li>
              ) : null}
            </ol>
            <Link to="/traces/coati" className="text-sm font-medium text-ink">
              Open the trace
            </Link>
          </div>
        ) : null}
        {trace && trace.status !== "done" ? (
          <p className="m-0 text-muted">
            Coati trace is {trace.status}
            {trace.step ? ` · ${trace.step}` : ""}.
          </p>
        ) : null}
      </div>
    </section>
  );
}
