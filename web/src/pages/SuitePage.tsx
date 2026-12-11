import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { ApiError, getSuite, runSuite } from "../api";
import { verdictLabel, verdictTone } from "../format";
import { Mark } from "../mark";

export function SuitePage() {
  const client = useQueryClient();
  const suite = useQuery({
    queryKey: ["suite"],
    queryFn: getSuite,
    refetchInterval: (result) => (result.state.data?.running ? 2000 : false),
  });
  const run = useMutation({
    mutationFn: runSuite,
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["suite"] });
    },
  });
  const data = suite.data;
  const counts = data?.counts;

  return (
    <div className="min-h-screen text-ink">
      <header className="flex h-[52px] items-center gap-4 border-b border-line px-4">
        <Link to="/" aria-label="cito home" className="flex text-ink">
          <Mark className="h-5 w-5" />
        </Link>
        <p className="m-0 text-quiet">Test suite</p>
        <Link to="/traces/coati" className="ml-auto text-muted no-underline">
          Traces
        </Link>
      </header>
      <main className="mx-auto flex max-w-[1040px] flex-col gap-7 px-6 py-12">
        <div className="flex flex-wrap items-end justify-between gap-5">
          <div className="flex flex-col gap-2">
            <h1 className="m-0 font-serif text-4xl font-medium tracking-tight">Test suite</h1>
            <p className="m-0 text-muted">Known loops must be caught. Controls must stay clean.</p>
          </div>
          <button
            type="button"
            disabled={run.isPending || data?.running}
            onClick={() => run.mutate()}
            className="h-[34px] rounded-md bg-light px-3.5 font-medium text-canvas disabled:opacity-60"
          >
            {data?.running || run.isPending ? "Running…" : "Run all"}
          </button>
        </div>
        {suite.isLoading ? <p className="text-muted">Loading the suite…</p> : null}
        {suite.isError ? (
          <p role="alert" className="text-accent">
            The suite could not be loaded.
          </p>
        ) : null}
        {run.isError ? (
          <p role="alert" className="text-accent">
            {run.error instanceof ApiError ? run.error.message : "The suite could not be started."}
          </p>
        ) : null}
        {data?.error ? (
          <p role="alert" className="text-accent">
            {data.error}
          </p>
        ) : null}
        {data ? (
          <>
            <div className="flex flex-wrap rounded-lg border border-line">
              <Stat label="Cases" value={counts?.cases ?? data.cases.length} />
              <Stat
                label="Loops caught"
                value={pair(counts?.loops_caught, counts?.loops_expected)}
                tone="accent"
              />
              <Stat label="False alarms" value={showCount(counts?.false_alarms)} tone="ok" />
              <Stat label="Uncheckable" value={showCount(counts?.uncheckable)} />
            </div>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[720px] border-separate border-spacing-0 overflow-hidden rounded-lg border border-line text-sm">
                <thead>
                  <tr className="bg-paper text-left text-xs font-medium text-quiet">
                    <th className="border-b border-line px-3.5 py-3">Case</th>
                    <th className="border-b border-line px-3.5 py-3">Kind</th>
                    <th className="border-b border-line px-3.5 py-3">Expected</th>
                    <th className="border-b border-line px-3.5 py-3">Result</th>
                    <th className="border-b border-line px-3.5 py-3">Note</th>
                  </tr>
                </thead>
                <tbody>
                  {data.cases.length === 0 ? (
                    <tr>
                      <td colSpan={5} className="px-3.5 py-4 text-muted">
                        No case files are loaded.
                      </td>
                    </tr>
                  ) : null}
                  {data.cases.map((row) => (
                    <tr key={row.id}>
                      <th className="border-b border-line px-3.5 py-3 text-left font-medium" scope="row">
                        <Link to={`/traces/${row.trace_id}`} className="no-underline">
                          {row.article} · “{row.phrase}”
                        </Link>
                      </th>
                      <td className="border-b border-line px-3.5 py-3 text-quiet">{row.kind}</td>
                      <td className={`border-b border-line px-3.5 py-3 font-mono text-[13px] ${toneClass(row.expected)}`}>
                        {verdictLabel(row.expected)}
                      </td>
                      <td className="border-b border-line px-3.5 py-3 font-mono text-[13px] text-quiet">
                        {row.actual ? verdictLabel(row.actual) : "not run"}
                        {row.passed === true ? " · pass" : row.passed === false ? " · fail" : ""}
                      </td>
                      <td className="border-b border-line px-3.5 py-3 text-quiet">{row.notes ?? ""}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="m-0 font-mono text-xs text-quiet">
              Raw API responses are cached in the repo, so a judge can rerun the suite offline and
              get the same graph file.
            </p>
          </>
        ) : null}
      </main>
    </div>
  );
}

function Stat({
  label,
  value,
  tone,
}: {
  label: string;
  value: string | number;
  tone?: "accent" | "ok";
}) {
  const color = tone === "accent" ? "text-accent" : tone === "ok" ? "text-ok" : "text-ink";
  return (
    <div className="flex min-w-[180px] flex-1 flex-col gap-1 border-l border-line px-5 py-4 first:border-l-0">
      <p className="m-0 text-xs text-quiet">{label}</p>
      <p className={`m-0 font-mono text-2xl ${color}`}>{value}</p>
    </div>
  );
}

function pair(caught: number | null | undefined, expected: number | undefined): string {
  if (caught === null || caught === undefined || expected === undefined) {
    return "unknown";
  }
  return `${caught} / ${expected}`;
}

function showCount(value: number | null | undefined): string {
  if (value === null || value === undefined) {
    return "unknown";
  }
  return String(value);
}

function toneClass(verdict: string): string {
  const tone = verdictTone(verdict);
  if (tone === "accent") {
    return "text-accent";
  }
  if (tone === "ok") {
    return "text-ok";
  }
  return "text-muted";
}
