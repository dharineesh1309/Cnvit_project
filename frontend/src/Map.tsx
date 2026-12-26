// Who and what is connected to the payment. Drawn only from the graph the backend sends.
import type { Graph, GraphNode } from "../../contract/types";
import { money } from "./ui";

const COLUMNS: GraphNode["kind"][] = ["PERSON", "DEVICE", "ACCOUNT", "PAYMENT", "VENDOR"];
const NAMES: Record<GraphNode["kind"], string> = {
  PERSON: "People", DEVICE: "Computers", ACCOUNT: "Logins", PAYMENT: "Payment", VENDOR: "Supplier", EVENT: "Other",
};
const W = 960, BOX = 122, TALL = 44, ROW = 88, TOP = 40;

export function EvidenceMap({ graph, pick, selected, amounts }: {
  graph: Graph; pick: (ref: string) => void; selected: string; amounts: Record<string, number>;
}) {
  if (!graph.nodes.length) return <p className="empty">The map appears once the first records are found.</p>;
  const by = COLUMNS.map((k) => graph.nodes.filter((n) => n.kind === k || (n.kind === "EVENT" && k === "PAYMENT")));
  const most = Math.max(...by.map((c) => c.length));
  const height = TOP + most * ROW;
  const at = new Map<string, { x: number; y: number }>();
  by.forEach((col, i) => col.forEach((n, j) =>
    at.set(n.id, { x: BOX / 2 + 1 + (i * (W - BOX - 2)) / (COLUMNS.length - 1), y: TOP + ((j + 0.5) * most * ROW) / col.length })));
  const name = new Map(graph.nodes.map((n) => [n.id, amounts[n.id] ? money(amounts[n.id]) : n.label]));
  // several facts between the same two things share one line
  const lines = new Map<string, { source: string; target: string; labels: string[]; refs: string[]; flagged: boolean }>();
  for (const e of graph.edges) {
    const k = `${e.source}|${e.target}`;
    const l = lines.get(k) ?? { source: e.source, target: e.target, labels: [], refs: [], flagged: false };
    if (!l.labels.includes(e.label)) l.labels.push(e.label);
    lines.set(k, { ...l, refs: [...l.refs, ...e.refs], flagged: l.flagged || e.flagged });
  }
  const drawn = [...lines.values()].filter((l) => at.has(l.source) && at.has(l.target)).sort((a, b) => Number(a.flagged) - Number(b.flagged));
  const say = drawn.map((l) => `${name.get(l.source)} ${l.labels.join(" and ")} ${name.get(l.target)}`).join(". ");
  return (
    <div className="map-scroll" tabIndex={0} role="group" aria-label="Evidence map">
      <svg viewBox={`0 0 ${W} ${height}`} className="map" role="img" aria-label={say}>
        {COLUMNS.map((k, i) => by[i].length > 0 && (
          <text key={k} x={BOX / 2 + 1 + (i * (W - BOX - 2)) / (COLUMNS.length - 1)} y={16} className="map-head">{NAMES[k]}</text>
        ))}
        {drawn.map((l) => {
          const s = at.get(l.source)!, t = at.get(l.target)!;
          const dir = t.x >= s.x ? 1 : -1;
          const x1 = s.x + (dir * BOX) / 2, x2 = t.x - (dir * BOX) / 2;
          const far = Math.abs(t.x - s.x) > 250;          // passes a column: bend around what is in it
          const lift = far ? (s.y + t.y < height ? -34 : 34) : 0;
          const mid = (x1 + x2) / 2;
          const on = l.refs.includes(selected);
          return (
            <g key={`${l.source}|${l.target}`} className={`edge${l.flagged ? " flagged" : ""}${on ? " on" : ""}`} onClick={() => l.refs[0] && pick(l.refs[0])}>
              <path d={`M${x1} ${s.y} C${mid} ${s.y + lift} ${mid} ${t.y + lift} ${x2} ${t.y}`} />
              <text x={mid} y={(s.y + t.y) / 2 + lift * 0.75 - 6}>{l.labels.join(", ")}</text>
            </g>
          );
        })}
        {graph.nodes.map((n) => {
          const p = at.get(n.id);
          if (!p) return null;
          const label = name.get(n.id)!;
          return (
            <g key={n.id} className={`node ${n.kind.toLowerCase()}${n.flagged ? " flagged" : ""}`}>
              <title>{label}</title>
              <rect x={p.x - BOX / 2} y={p.y - TALL / 2} width={BOX} height={TALL} rx={6} />
              <text x={p.x} y={p.y + 5}>{label.length > 14 ? `${label.slice(0, 13)}…` : label}</text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}
