import { useMutation, useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { createTrace, getChart, getSuite, getTrace } from "../api";
import { countPhrases, formatWhen, verdictLabel } from "../format";
import { Mark } from "../mark";
import { Swimlane } from "../Swimlane";

const PREVIEW = "coati";

export function Landing() {
  const navigate = useNavigate();
  const client = useQueryClient();
  const [article, setArticle] = useState("Coati");
  const [phrase, setPhrase] = useState("Brazilian aardvark");
  const [copied, setCopied] = useState(false);
  const preview = useQuery({ queryKey: ["trace", PREVIEW], queryFn: () => getTrace(PREVIEW) });
  const chart = useQuery({
    queryKey: ["chart", PREVIEW],
    queryFn: () => getChart(PREVIEW),
    enabled: preview.data?.status === "done",
  });
  const suite = useQuery({ queryKey: ["suite"], queryFn: getSuite });
  const traces = useQueries({
    queries: (suite.data?.cases ?? []).map((row) => ({
      queryKey: ["trace", row.trace_id],
      queryFn: () => getTrace(row.trace_id),
    })),
  });
  const trace = useMutation({
    mutationFn: ({ article, phrase }: { article: string; phrase: string }) =>
      createTrace(article, phrase),
    onSuccess: async (traceId) => {
      await client.invalidateQueries({ queryKey: ["suite"] });
      navigate(`/traces/${traceId}`);
    },
  });

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const title = article.trim();
    const claim = phrase.trim();
    if (!title || !claim || trace.isPending) {
      return;
    }
    trace.mutate({ article: title, phrase: claim });
  }

  async function copyCommand() {
    const command = `cito trace ${shellQuote(article.trim() || "Coati")} ${shellQuote(phrase.trim() || "Brazilian aardvark")}`;
    await navigator.clipboard.writeText(command);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1500);
  }

  const previewTrace = preview.data;
  const caseCount = suite.data?.cases.length;
  const spans = survivalSpans(suite.data?.cases ?? [], traces.map((item) => item.data));

  return (
    <div className="min-h-screen text-ink">
      <header className="mx-auto flex max-w-[1280px] flex-wrap items-center justify-between gap-5 px-6 py-4 sm:px-8">
        <Link to="/" className="flex items-center gap-3 text-[26px] font-semibold tracking-tight no-underline">
          <Mark />
          cito
        </Link>
        <nav
          aria-label="Main"
          className="flex flex-wrap gap-1 rounded-full border border-line-strong bg-paper p-1.5 text-base font-medium"
        >
          <a href="#figures" className="rounded-full px-4 py-2 text-muted no-underline">
            Figures
          </a>
          <a href="#method" className="rounded-full px-4 py-2 text-muted no-underline">
            Method
          </a>
          <Link to="/suite" className="rounded-full px-4 py-2 text-muted no-underline">
            Test suite
          </Link>
          <a href="https://relatedb.ai" className="rounded-full px-4 py-2 text-muted no-underline">
            Relate
          </a>
          <a
            href="https://github.com/venvennnn/citogenesis"
            className="rounded-full px-4 py-2 text-muted no-underline"
          >
            GitHub
          </a>
        </nav>
        <div className="flex gap-2.5">
          <a
            href="https://github.com/venvennnn/citogenesis"
            className="flex h-11 items-center rounded-md border border-line-strong bg-paper px-4 font-semibold no-underline"
          >
            Star on GitHub
          </a>
          <a
            href="#trace"
            className="flex h-11 items-center rounded-md bg-light px-4 font-semibold text-canvas no-underline"
          >
            Trace a claim
          </a>
        </div>
      </header>

      <main className="mx-auto max-w-[1280px] px-6 sm:px-8">
        <section className="flex min-h-[640px] flex-wrap items-center gap-10 py-8">
          <div className="flex min-w-0 flex-[1_1_560px] flex-col gap-8">
            <h1 className="m-0 font-serif text-5xl leading-[1.02] font-medium tracking-tight sm:text-[76px]">
              Find the facts that
              <br />
              <span className="text-ok">cite themselves.</span>
            </h1>
            <p className="m-0 max-w-[560px] text-xl leading-normal text-muted">
              A rumour gets added to Wikipedia, a newspaper repeats it, and Wikipedia cites the
              newspaper. cito finds that loop and shows every dated link.
            </p>
            <div className="flex flex-wrap gap-3.5">
              <a
                href="#trace"
                className="flex h-[58px] items-center rounded bg-ok px-8 text-[17px] font-semibold text-[#04110C] no-underline"
              >
                Trace a claim
              </a>
              <Link
                to="/suite"
                className="flex h-[58px] items-center rounded border border-line-strong bg-[#0F141D] px-8 text-[17px] font-semibold no-underline"
              >
                See the test cases
              </Link>
            </div>
            <p className="kicker m-0 text-sm text-quiet">
              {caseCount === undefined ? (
                "Loading the graph…"
              ) : (
                <>
                  <span className="text-ok">{caseCount}</span> documented cases ·{" "}
                  <span className="text-ink">1</span> graph file
                </>
              )}
            </p>
            <p className="kicker m-0 text-[13px] text-faint">
              Built on{" "}
              <span className="font-sans text-base font-semibold tracking-normal text-ink normal-case">
                Relate by Neo4j
              </span>
            </p>
          </div>
          <div className="flex min-w-0 flex-[1_1_420px] justify-center">
            <LoopMark />
          </div>
        </section>

        <section id="trace" className="pb-16">
          <form
            onSubmit={onSubmit}
            className="flex flex-col gap-4 rounded-2xl border border-line bg-card p-6 sm:p-8"
          >
            <p className="kicker m-0 text-[13px] text-ok">Trace a claim</p>
            <div className="flex flex-wrap gap-3">
              <label className="flex min-w-[220px] flex-1 flex-col gap-2">
                <span className="text-sm text-quiet">Wikipedia article</span>
                <input
                  value={article}
                  onChange={(event) => setArticle(event.target.value)}
                  className="h-12 rounded-md border border-line-strong bg-paper px-3.5"
                  autoComplete="off"
                />
              </label>
              <label className="flex min-w-[220px] flex-1 flex-col gap-2">
                <span className="text-sm text-quiet">Claim phrase</span>
                <input
                  value={phrase}
                  onChange={(event) => setPhrase(event.target.value)}
                  className="h-12 rounded-md border border-line-strong bg-paper px-3.5"
                  autoComplete="off"
                />
              </label>
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <button
                type="submit"
                disabled={trace.isPending}
                className="h-12 rounded bg-ok px-6 font-semibold text-[#04110C] disabled:opacity-60"
              >
                {trace.isPending ? "Tracing…" : "Trace"}
              </button>
              <button
                type="button"
                onClick={() => void copyCommand()}
                className="h-12 rounded border border-line-strong bg-paper px-5 font-mono text-[13px] text-muted"
              >
                {copied ? "Copied" : "Copy CLI command"}
              </button>
            </div>
            {trace.isError ? (
              <p className="m-0 text-sm text-accent" role="alert">
                {trace.error instanceof Error ? trace.error.message : "The trace could not start."}
              </p>
            ) : null}
          </form>
        </section>

        <section id="figures" className="flex flex-col gap-7 py-10 pb-16">
          <p className="kicker m-0 text-sm font-medium text-ok">Figures</p>
          <h2 className="m-0 max-w-[900px] font-serif text-4xl leading-tight font-medium tracking-tight sm:text-[56px]">
            A joke became a citation. Here’s how.
          </h2>
          <p className="m-0 max-w-[760px] text-xl leading-relaxed text-muted">
            Every node is a dated record from the graph: an edit, a published article, a book.
            Every arrow is a relationship Relate walked. Anything we couldn’t confirm is drawn
            dashed and grey.
          </p>
        </section>

        <section className="flex flex-wrap items-start gap-12 pb-24">
          <div className="min-w-0 flex-[1_1_760px]">
            {chart.data ? (
              <Swimlane chart={chart.data} />
            ) : (
              <p className="m-0 rounded-[14px] border border-line bg-card p-6 text-muted">
                {preview.isError ? "The Coati chart is not in the graph." : "Loading the Coati chart…"}
              </p>
            )}
          </div>
          <div className="flex min-w-0 flex-[1_1_280px] flex-col gap-4">
            <h3 className="m-0 text-[26px] leading-snug font-medium">
              {previewTrace?.article && previewTrace.phrase
                ? `${previewTrace.article}: “${previewTrace.phrase}”`
                : "Coati"}
            </h3>
            <p className="m-0 text-[17px] leading-relaxed text-muted">
              {previewTrace?.verdict
                ? `${verdictLabel(previewTrace.verdict)}. ${countPhrases(previewTrace.counts).join(" · ")}`
                : "Loading the trace…"}
            </p>
            <p className="m-0 border-l border-line-strong pl-5 text-[15px] leading-relaxed text-quiet">
              Dates, revision ids, and citation windows come from the stored graph. A dashed grey
              edge means the cite-back is unconfirmed.
            </p>
            {previewTrace?.id ? (
              <Link to={`/traces/${previewTrace.id}`} className="text-ok no-underline">
                Open the full trace
              </Link>
            ) : null}
          </div>
        </section>

        <section className="flex flex-wrap items-start gap-12 pb-28">
          <figure className="m-0 min-w-0 flex-[1_1_760px] overflow-hidden rounded-[14px] border border-line bg-card">
            <div className="kicker flex flex-wrap justify-between gap-3 border-b border-line px-6 py-4 text-[13px] text-quiet">
              <span>
                Fig. 02 · <span className="text-muted">How long the claim survived</span>
              </span>
              <span className="flex gap-4 normal-case tracking-normal">
                <span>● first edit</span>
                <span>○ debunk</span>
              </span>
            </div>
            <Survival spans={spans} />
          </figure>
          <div className="flex min-w-0 flex-[1_1_280px] flex-col gap-4">
            <h3 className="m-0 text-[26px] leading-snug font-medium">From the first edit to the debunk</h3>
            <p className="m-0 text-[17px] leading-relaxed text-muted">
              Each bar is a case whose graph records both an unsourced add and a later debunk.
            </p>
            <p className="m-0 border-l border-line-strong pl-5 text-[15px] leading-relaxed text-quiet">
              The length is the graph’s years-until-debunk count. Cases without that count are left
              off the figure.
            </p>
          </div>
        </section>

        <section id="method" className="flex flex-col gap-10 pb-24">
          <p className="kicker m-0 text-sm font-medium text-ok">How it works</p>
          <div className="grid grid-cols-1 gap-0 border-t border-line md:grid-cols-3">
            <Method
              step="T0"
              title="When did it appear?"
              body="A search over the article’s full edit history finds the edit that added the claim, and whether it had a source."
            />
            <Method
              step="T1"
              title="When was the source printed?"
              body="Each cited page is dated from its own metadata, or from its earliest copy in the Wayback Machine."
              border
            />
            <Method
              step="T2"
              title="Does the proof loop back?"
              body="Relate walks the dated graph. If the only proof came after the claim, it’s flagged as a suspected loop."
              border
              accent
            />
          </div>
        </section>

        <section className="flex flex-wrap items-end justify-between gap-8 border-t border-line py-20">
          <h2 className="m-0 max-w-[760px] font-serif text-4xl leading-tight font-medium tracking-tight sm:text-[56px]">
            We show the timing.
            <br />
            <span className="text-ok">You judge the copying.</span>
          </h2>
          <a
            href="#trace"
            className="flex h-[58px] items-center rounded bg-ok px-8 text-[17px] font-semibold text-[#04110C] no-underline"
          >
            Trace a claim
          </a>
        </section>

        <footer className="kicker flex flex-wrap justify-between gap-4 border-t border-line py-7 text-xs text-faint">
          <span>cito · Relate by Neo4j hackathon · Apache 2.0</span>
          <span>Relate · Cypher · MediaWiki API · Wayback Machine</span>
        </footer>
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
    <div className={`flex flex-col gap-3.5 pt-8 ${border ? "md:border-l md:border-line md:px-8" : "md:pr-8"}`}>
      <p className={`kicker m-0 text-[13px] ${accent ? "text-accent" : "text-ok"}`}>{step}</p>
      <h3 className="m-0 font-serif text-[32px] font-medium">{title}</h3>
      <p className="m-0 text-base leading-relaxed text-quiet">{body}</p>
    </div>
  );
}

function LoopMark() {
  return (
    <svg
      role="img"
      aria-label="A ring of dots, with one arc that loops back: a citation loop"
      viewBox="0 0 560 560"
      className="h-auto w-full max-w-[560px]"
    >
      <g fill="none" strokeLinecap="round">
        <circle cx="280" cy="280" r="250" stroke="#1E7A5C" strokeWidth="3" strokeDasharray="0.1 11" opacity="0.7" />
        <circle cx="280" cy="280" r="236" stroke="#2BB585" strokeWidth="3.5" strokeDasharray="0.1 9" />
        <circle cx="280" cy="280" r="222" stroke="#34E3A6" strokeWidth="2.5" strokeDasharray="0.1 13" opacity="0.8" />
        <circle cx="280" cy="280" r="208" stroke="#2BB585" strokeWidth="4" strokeDasharray="0.1 17" opacity="0.9" />
        <circle cx="280" cy="280" r="194" stroke="#1E7A5C" strokeWidth="3" strokeDasharray="0.1 8" />
        <circle cx="280" cy="280" r="180" stroke="#34E3A6" strokeWidth="2" strokeDasharray="0.1 12" opacity="0.6" />
        <circle cx="280" cy="280" r="164" stroke="#1E7A5C" strokeWidth="3" strokeDasharray="0.1 15" opacity="0.6" />
        <circle cx="280" cy="280" r="146" stroke="#174D3C" strokeWidth="2.5" strokeDasharray="0.1 10" />
        <ellipse cx="280" cy="280" rx="236" ry="80" stroke="#1E7A5C" strokeWidth="2.5" strokeDasharray="0.1 9" opacity="0.7" />
        <ellipse cx="280" cy="280" rx="80" ry="236" stroke="#174D3C" strokeWidth="2.5" strokeDasharray="0.1 9" opacity="0.7" />
        <path d="M 280 72 A 208 208 0 1 1 103 170" stroke="#FF7A59" strokeWidth="3" strokeDasharray="10 8" />
        <path d="M 99 154 L 103 170 L 119 166" stroke="#FF7A59" strokeWidth="3" />
      </g>
      <g>
        <circle cx="280" cy="72" r="7" fill="#34E3A6" />
        <circle cx="460" cy="384" r="7" fill="#E8ECF1" />
        <circle cx="103" cy="170" r="7" fill="#FF7A59" />
      </g>
      <g fontFamily="JetBrains Mono, monospace" fontSize="13" letterSpacing="2">
        <text x="298" y="62" fill="#34E3A6">
          T0 · ADDED
        </text>
        <text x="380" y="420" fill="#C9D0DB">
          T1 · REPEATED
        </text>
        <text x="20" y="140" fill="#FF7A59">
          T2 · CITED BACK
        </text>
      </g>
    </svg>
  );
}

interface Span {
  id: string;
  label: string;
  years: number;
  started: string | null;
}

function survivalSpans(
  cases: { trace_id: string; article: string; phrase: string }[],
  documents: Array<{ status?: string; counts?: Record<string, number | null>; timeline?: { kind: string; when: string | null }[] } | undefined>,
): Span[] {
  const spans: Span[] = [];
  cases.forEach((row, index) => {
    const document = documents[index];
    const years = document?.counts?.years_until_debunk;
    if (document?.status !== "done" || typeof years !== "number") {
      return;
    }
    const added = (document.timeline ?? []).find((event) => event.kind === "added" && event.when);
    spans.push({
      id: row.trace_id,
      label: `${row.article} · “${row.phrase}”`,
      years,
      started: added?.when ?? null,
    });
  });
  return spans;
}

function Survival({ spans }: { spans: Span[] }) {
  if (spans.length === 0) {
    return <p className="m-0 p-6 text-muted">No debunk interval is in the graph yet.</p>;
  }
  const max = Math.max(...spans.map((span) => span.years), 1);
  return (
    <div className="flex flex-col gap-5 p-6">
      {spans.map((span) => (
        <div key={span.id} className="grid items-center gap-3 sm:grid-cols-[240px_1fr]">
          <p className="m-0 text-sm font-medium">{span.label}</p>
          <div className="flex items-center gap-3">
            <div className="h-2 flex-1 rounded-full bg-[#0E2A24]">
              <div
                className="h-2 rounded-full bg-ok"
                style={{ width: `${Math.max((span.years / max) * 100, span.years === 0 ? 2 : 0)}%` }}
              />
            </div>
            <p className="m-0 min-w-[160px] font-mono text-[13px] text-ok">
              {span.started ? `${formatWhen(span.started)} · ` : ""}
              {span.years.toFixed(1)} years
            </p>
          </div>
        </div>
      ))}
    </div>
  );
}

function shellQuote(value: string): string {
  return `'${value.replaceAll("'", `'\\''`)}'`;
}
