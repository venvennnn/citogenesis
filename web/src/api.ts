export type VerdictName =
  | "LOOP_SUSPECTED"
  | "ECHO_NO_LOOP"
  | "CLEAN"
  | "UNCHECKABLE"
  | "INCONCLUSIVE";

export type CheckState = "yes" | "no" | "unknown";

export interface Provenance {
  source_url: string | null;
  method: string | null;
  confidence: string | null;
  fetched_at: string | null;
}

export interface TraceEvent {
  kind: string;
  label: string;
  epoch: number | null;
  when: string | null;
  revid: number | null;
  url: string | null;
}

export interface TraceDiff {
  revid: number | null;
  ts: string | null;
  user: string | null;
  comment: string | null;
  source_url: string | null;
  sourced: boolean | null;
  sentence: string | null;
  before: string | null;
  after: string | null;
  no_ref: boolean;
}

export interface TraceCheck {
  id: string;
  state: CheckState;
  detail: string;
}

export interface TraceDocument {
  id: string | null;
  status: "queued" | "running" | "done" | "error" | string;
  step: string | null;
  progress: number | null;
  article: string | null;
  phrase: string | null;
  error: string | null;
  fetched_at: string | null;
  verdict: VerdictName | null;
  reasons: string[];
  counts: Record<string, number | null>;
  checks: TraceCheck[];
  timeline: TraceEvent[];
  diff: TraceDiff | null;
}

export interface ChartNode {
  id: string;
  label: string;
  lane: string;
  epoch: number | null;
  detail: string | null;
  provenance: Provenance;
  x: number | null;
  y: number;
  undated: boolean;
}

export interface ChartEdge {
  id: string;
  source: string;
  target: string;
  type: "repeats" | "cites_back" | "unconfirmed" | "debunk";
}

export interface ChartLane {
  id: string;
  label: string;
  subtitle: string;
}

export interface ChartDocument {
  lanes: ChartLane[];
  nodes: ChartNode[];
  edges: ChartEdge[];
  summary: string;
}

export interface SuiteCase {
  id: string;
  article: string;
  phrase: string;
  kind: string;
  expected: VerdictName;
  actual: VerdictName | null;
  passed: boolean | null;
  notes: string | null;
  trace_id: string;
}

export interface SuiteDocument {
  running: boolean;
  error?: string;
  cases: SuiteCase[];
  counts: {
    cases?: number;
    loops_caught?: number | null;
    loops_expected?: number;
    false_alarms?: number | null;
    uncheckable?: number | null;
  };
}

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function readError(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: string; title?: string };
    return body.detail || body.title || response.statusText;
  } catch {
    return response.statusText || "Request failed";
  }
}

async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(path);
  if (!response.ok) {
    throw new ApiError(response.status, await readError(response));
  }
  return (await response.json()) as T;
}

export function getTrace(id: string): Promise<TraceDocument> {
  return getJson(`/api/traces/${encodeURIComponent(id)}`);
}

export function getChart(id: string): Promise<ChartDocument> {
  return getJson(`/api/traces/${encodeURIComponent(id)}/chart`);
}

export function getSuite(): Promise<SuiteDocument> {
  return getJson("/api/suite");
}

export async function createTrace(article: string, phrase: string): Promise<string> {
  const response = await fetch("/api/traces", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ article, phrase }),
  });
  if (!response.ok) {
    throw new ApiError(response.status, await readError(response));
  }
  const body = (await response.json()) as { trace_id?: string };
  if (!body.trace_id) {
    throw new ApiError(response.status, "The server did not return a trace id");
  }
  return body.trace_id;
}

export async function runSuite(): Promise<void> {
  const response = await fetch("/api/suite/run", { method: "POST" });
  if (!response.ok) {
    throw new ApiError(response.status, await readError(response));
  }
}
