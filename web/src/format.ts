const MONTHS = [
  "Jan",
  "Feb",
  "Mar",
  "Apr",
  "May",
  "Jun",
  "Jul",
  "Aug",
  "Sep",
  "Oct",
  "Nov",
  "Dec",
] as const;

export function formatWhen(value: string | null | undefined): string {
  if (!value) {
    return "unknown";
  }
  const match = /^(\d{4})-(\d{2})(?:-(\d{2}))?/.exec(value);
  if (!match) {
    return value;
  }
  const year = match[1];
  const month = Number(match[2]);
  const day = match[3];
  if (!day) {
    return `${MONTHS[month - 1] ?? match[2]} ${year}`;
  }
  return `${MONTHS[month - 1] ?? match[2]} ${Number(day)}, ${year}`;
}

export function utcYear(epoch: number): number {
  return new Date(epoch * 1000).getUTCFullYear();
}

export function verdictLabel(verdict: string | null): string {
  switch (verdict) {
    case "LOOP_SUSPECTED":
      return "Loop suspected";
    case "ECHO_NO_LOOP":
      return "Echo, no loop";
    case "CLEAN":
      return "Clean";
    case "UNCHECKABLE":
      return "Uncheckable";
    case "INCONCLUSIVE":
      return "Inconclusive";
    default:
      return "Not run";
  }
}

export function verdictTone(verdict: string | null): "accent" | "ok" | "muted" {
  if (verdict === "LOOP_SUSPECTED") {
    return "accent";
  }
  if (verdict === "CLEAN") {
    return "ok";
  }
  return "muted";
}

const COUNT_LABELS: Record<string, (value: number) => string> = {
  unsourced_edits: (value) =>
    value === 1 ? "1 unsourced edit" : `${value} unsourced edits`,
  outlets_repeating: (value) =>
    value === 1 ? "1 outlet repeats it" : `${value} outlets repeat it`,
  downstream_works: (value) =>
    value === 1 ? "1 downstream work" : `${value} downstream works`,
  loops_closed: (value) => (value === 1 ? "1 loop closed" : `${value} loops closed`),
  years_until_debunk: (value) => `${value} years until debunk`,
};

export function countPhrases(counts: Record<string, number | null> | undefined): string[] {
  if (!counts) {
    return [];
  }
  const phrases: string[] = [];
  for (const [key, format] of Object.entries(COUNT_LABELS)) {
    const value = counts[key];
    if (typeof value === "number") {
      phrases.push(format(value));
    }
  }
  return phrases;
}
