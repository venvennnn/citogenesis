import { scaleLinear } from "d3-scale";
import { curveBumpX, line } from "d3-shape";
import { useEffect, useMemo, useRef, useState } from "react";
import type { ChartDocument, ChartEdge, ChartNode, Provenance } from "./api";
import { formatWhen, utcYear } from "./format";

const LANE_H = 132;
const AXIS = 40;
const NODE_R = 7;

interface Box {
  x: number;
  y: number;
  w: number;
  h: number;
}

interface PlacedLabel {
  id: string;
  text: string;
  x: number;
  y: number;
}

const EDGE_STYLE: Record<ChartEdge["type"], { stroke: string; dash?: string }> = {
  repeats: { stroke: "#4A5468" },
  cites_back: { stroke: "#FF7A59", dash: "7 5" },
  unconfirmed: { stroke: "#4A5468", dash: "5 5" },
  debunk: { stroke: "#34E3A6" },
};

function overlaps(a: Box, b: Box): boolean {
  const gap = 8;
  return a.x < b.x + b.w + gap && a.x + a.w + gap > b.x && a.y < b.y + b.h + gap && a.y + a.h + gap > b.y;
}

function placeLabel(anchorX: number, anchorY: number, text: string, taken: Box[]): PlacedLabel | null {
  const w = Math.min(160, Math.max(56, text.length * 7.4));
  const h = 16;
  const options: Box[] = [
    { x: anchorX - w / 2, y: anchorY - NODE_R - h - 6, w, h },
    { x: anchorX - w / 2, y: anchorY + NODE_R + 6, w, h },
    { x: anchorX - w - 10, y: anchorY - h / 2, w, h },
    { x: anchorX + 10, y: anchorY - h / 2, w, h },
  ];
  const chosen = options.find((option) => taken.every((box) => !overlaps(option, box)));
  if (!chosen) {
    return null;
  }
  taken.push(chosen);
  return { id: text, text, x: chosen.x, y: chosen.y };
}

function provenanceText(provenance: Provenance): string {
  const parts = [
    provenance.source_url ? `URL ${provenance.source_url}` : "URL unknown",
    provenance.method ? `method ${provenance.method}` : "method unknown",
    provenance.confidence ? `confidence ${provenance.confidence}` : "confidence unknown",
    provenance.fetched_at ? `fetched ${provenance.fetched_at}` : "fetched unknown",
  ];
  return parts.join(". ");
}

export function Swimlane({ chart }: { chart: ChartDocument }) {
  const [table, setTable] = useState(false);
  const [hover, setHover] = useState<{ node: ChartNode; text: string } | null>(null);
  const scroller = useRef<HTMLDivElement>(null);

  const layout = useMemo(() => {
    const dated = chart.nodes.filter((node) => typeof node.x === "number");
    const epochs = dated.map((node) => node.x).filter((value): value is number => value !== null);
    const min = epochs.length ? Math.min(...epochs) : 0;
    const max = epochs.length ? Math.max(...epochs) : min + 1;
    const startYear = epochs.length ? utcYear(min) : 0;
    const endYear = epochs.length ? Math.max(utcYear(max), startYear + 1) : startYear + 1;
    const span = Math.max(endYear - startYear, 1);
    const step = span > 40 ? 10 : span > 20 ? 5 : span > 12 ? 2 : 1;
    const years: number[] = [];
    if (epochs.length) {
      for (let year = startYear; year <= endYear; year += step) {
        years.push(year);
      }
      if (years[years.length - 1] !== endYear) {
        years.push(endYear);
      }
    }
    const px = span > 40 ? 36 : span > 16 ? 64 : 110;
    const plotW = Math.max(520, span * px);
    const undated = chart.nodes.some((node) => node.undated);
    const width = plotW + (undated ? 120 : 16);
    const height = Math.max(chart.lanes.length, 1) * LANE_H + AXIS;
    const domainStart = Date.UTC(startYear, 0, 1) / 1000;
    const domainEnd = Date.UTC(endYear, 11, 31) / 1000;
    const xScale = scaleLinear()
      .domain([domainStart, domainEnd === domainStart ? domainStart + 1 : domainEnd])
      .range([28, plotW - 24]);
    const yOf = (laneIndex: number) => laneIndex * LANE_H + 58;
    const point = new Map<string, { x: number; y: number }>();
    for (const node of chart.nodes) {
      const y = yOf(node.y);
      const x = node.undated || node.x === null ? plotW + 48 : xScale(node.x);
      point.set(node.id, { x, y });
    }
    const taken: Box[] = [];
    for (const node of chart.nodes) {
      const at = point.get(node.id);
      if (!at) {
        continue;
      }
      taken.push({ x: at.x - NODE_R, y: at.y - NODE_R, w: NODE_R * 2, h: NODE_R * 2 });
    }
    const labels: PlacedLabel[] = [];
    for (const node of chart.nodes) {
      const at = point.get(node.id);
      if (!at) {
        continue;
      }
      const text = node.label.length > 28 ? `${node.label.slice(0, 26)}…` : node.label;
      const placed = placeLabel(at.x, at.y, text, taken);
      if (placed) {
        labels.push({ ...placed, id: node.id });
      }
    }
    const curve = line<[number, number]>().curve(curveBumpX);
    const edges = chart.edges.flatMap((edge) => {
      const from = point.get(edge.source);
      const to = point.get(edge.target);
      if (!from || !to) {
        return [];
      }
      const d = curve([
        [from.x, from.y],
        [to.x, to.y],
      ]);
      return d ? [{ ...edge, d }] : [];
    });
    const loopEdge = edges.find((edge) => edge.type === "cites_back");
    const focusX = loopEdge ? (point.get(loopEdge.source)?.x ?? null) : null;
    return { width, height, years, xScale, point, labels, edges, undated, plotEnd: plotW - 24, focusX };
  }, [chart]);

  useEffect(() => {
    const node = scroller.current;
    if (!node || layout.focusX === null) {
      return;
    }
    node.scrollLeft = Math.max(0, layout.focusX - node.clientWidth * 0.28);
  }, [layout]);

  return (
    <section
      aria-label="Laundering map"
      className="flex flex-col gap-3 rounded-[14px] border border-line bg-card p-5"
    >
      <div className="flex flex-wrap items-baseline justify-between gap-3">
        <h2 className="kicker m-0 text-[13px] font-medium text-quiet">
          Fig. 01 · <span className="text-ink">Laundering map</span>
        </h2>
        <div className="flex flex-wrap items-center gap-4 text-xs text-muted">
          <Legend swatch="solid" color="#4A5468" label="repeats" />
          <Legend swatch="dashed" color="#FF7A59" label="cited back" />
          <Legend swatch="dashed" color="#4A5468" label="unconfirmed" />
          <Legend swatch="solid" color="#34E3A6" label="debunk" />
          <button
            type="button"
            className="h-8 rounded-md border border-line-strong bg-canvas px-3 text-[13px] text-ink"
            aria-pressed={table}
            onClick={() => setTable((value) => !value)}
          >
            {table ? "View as chart" : "View as table"}
          </button>
        </div>
      </div>
      {table ? (
        <ChartTable chart={chart} />
      ) : (
        <>
        <div className="flex min-w-0">
          <div className="w-24 shrink-0 border-r border-line pr-2 sm:w-[132px] sm:pr-3" style={{ height: layout.height }}>
            {chart.lanes.map((lane) => (
              <div key={lane.id} className="flex h-[132px] flex-col justify-center gap-0.5">
                <p className="m-0 text-[13px] font-semibold">{lane.label}</p>
                <p className="m-0 text-[11px] text-muted">{lane.subtitle}</p>
              </div>
            ))}
          </div>
          <div ref={scroller} className="min-w-0 flex-1 overflow-x-auto">
          <svg
            role="img"
            aria-label={chart.summary}
            width={layout.width}
            height={layout.height}
            className="block font-sans"
          >
            {chart.lanes.map((lane, index) =>
              index % 2 === 0 ? (
                <rect
                  key={lane.id}
                  x="0"
                  y={index * LANE_H + 16}
                  width={layout.width}
                  height={LANE_H - 8}
                  fill="#0B1018"
                />
              ) : null
            )}
            <line
              x1={28}
              y1={layout.height - 22}
              x2={layout.plotEnd}
              y2={layout.height - 22}
              stroke="#232B3A"
            />
            {layout.years.map((year) => {
              const x = layout.xScale(Date.UTC(year, 0, 1) / 1000);
              return (
                <g key={year}>
                  <line x1={x} y1={layout.height - 26} x2={x} y2={layout.height - 18} stroke="#232B3A" />
                  <text
                    x={x}
                    y={layout.height - 6}
                    textAnchor="middle"
                    fill="#9AA3B2"
                    fontSize="11"
                    fontFamily="Geist Mono, ui-monospace, monospace"
                  >
                    {year}
                  </text>
                </g>
              );
            })}
            {layout.undated ? (
              <text
                x={layout.plotEnd + 70}
                y={layout.height - 6}
                textAnchor="middle"
                fill="#7A8396"
                fontSize="11"
                fontFamily="Geist Mono, ui-monospace, monospace"
              >
                undated
              </text>
            ) : null}
            <defs>
              <marker id="arrow-muted" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="8" markerHeight="8" orient="auto">
                <path d="M0 0 L8 4 L0 8 Z" fill="#4A5468" />
              </marker>
              <marker id="arrow-accent" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="8" markerHeight="8" orient="auto">
                <path d="M0 0 L8 4 L0 8 Z" fill="#FF7A59" />
              </marker>
              <marker id="arrow-ok" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="8" markerHeight="8" orient="auto">
                <path d="M0 0 L8 4 L0 8 Z" fill="#34E3A6" />
              </marker>
            </defs>
            {layout.edges.map((edge) => {
              const style = EDGE_STYLE[edge.type];
              const marker =
                edge.type === "cites_back"
                  ? "url(#arrow-accent)"
                  : edge.type === "debunk"
                    ? "url(#arrow-ok)"
                    : "url(#arrow-muted)";
              return (
                <path
                  key={edge.id}
                  d={edge.d}
                  fill="none"
                  stroke={style.stroke}
                  strokeWidth={edge.type === "cites_back" ? 2.5 : 1.5}
                  strokeDasharray={style.dash}
                  markerEnd={marker}
                />
              );
            })}
            {chart.nodes.map((node) => {
              const at = layout.point.get(node.id);
              if (!at) {
                return null;
              }
              const accent = node.lane === "debunk" || chart.edges.some(
                (edge) => edge.type === "debunk" && (edge.source === node.id || edge.target === node.id),
              );
              const loop = chart.edges.some(
                (edge) => edge.type === "cites_back" && (edge.source === node.id || edge.target === node.id),
              );
              const stroke = accent ? "#34E3A6" : loop ? "#FF7A59" : "#9AA3B2";
              const fill = accent ? "#0E2A24" : loop ? "#2A120C" : "#05070C";
              return (
                <circle
                  key={node.id}
                  cx={at.x}
                  cy={at.y}
                  r={NODE_R}
                  fill={fill}
                  stroke={stroke}
                  strokeWidth="2"
                  tabIndex={0}
                  role="img"
                  aria-label={`${node.label}. ${node.undated ? "Date unknown." : formatWhen(node.detail)} ${provenanceText(node.provenance)}`}
                  onMouseEnter={() => setHover({ node, text: provenanceText(node.provenance) })}
                  onMouseLeave={() => setHover(null)}
                  onFocus={() => setHover({ node, text: provenanceText(node.provenance) })}
                  onBlur={() => setHover(null)}
                />
              );
            })}
            {layout.labels.map((label) => (
              <text key={label.id} x={label.x} y={label.y + 12} fill="#E8ECF1" fontSize="12" fontWeight="600">
                {label.text}
              </text>
            ))}
          </svg>
          </div>
        </div>
        {hover ? (
          <p className="m-0 max-w-3xl break-all font-mono text-xs leading-5 text-muted">{hover.text}</p>
        ) : (
          <p className="m-0 font-mono text-xs text-quiet">Hover a point for its source, method, and confidence.</p>
        )}
        </>
      )}
    </section>
  );
}

function Legend({ swatch, color, label }: { swatch: "solid" | "dashed"; color: string; label: string }) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <span
        className="inline-block w-4"
        style={{
          borderTop: `2px ${swatch === "dashed" ? "dashed" : "solid"} ${color}`,
        }}
      />
      {label}
    </span>
  );
}

function ChartTable({ chart }: { chart: ChartDocument }) {
  const lanes = new Map(chart.lanes.map((lane) => [lane.id, lane.label]));
  return (
    <div className="overflow-x-auto">
      <table className="w-full border-collapse text-left text-sm">
        <caption className="sr-only">{chart.summary}</caption>
        <thead>
          <tr className="border-b border-line text-xs text-quiet">
            <th className="px-2 py-2 font-medium">Node</th>
            <th className="px-2 py-2 font-medium">Lane</th>
            <th className="px-2 py-2 font-medium">Date</th>
            <th className="px-2 py-2 font-medium">Provenance</th>
          </tr>
        </thead>
        <tbody>
          {chart.nodes.map((node) => (
            <tr key={node.id} className="border-b border-line">
              <th className="px-2 py-2 font-medium" scope="row">
                {node.label}
              </th>
              <td className="px-2 py-2 text-muted">{lanes.get(node.lane) ?? node.lane}</td>
              <td className="px-2 py-2 font-mono text-xs text-muted">
                {node.undated ? "unknown" : formatWhen(node.detail)}
              </td>
              <td className="px-2 py-2 font-mono text-xs text-muted">{provenanceText(node.provenance)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
