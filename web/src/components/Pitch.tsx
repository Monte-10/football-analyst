import { useState } from "react";
import type { NetworkNode, Shot } from "../api";
import { useT } from "../i18n";

const LINE = { fill: "none", stroke: "var(--pitch-line)", strokeWidth: 0.35 } as const;

/** StatsBomb pitch: 120 × 80, attacking left to right. */
function FullPitchLines() {
  return (
    <g>
      <rect x={0} y={0} width={120} height={80} fill="var(--pitch)" />
      <rect x={0} y={0} width={120} height={80} {...LINE} />
      <line x1={60} y1={0} x2={60} y2={80} {...LINE} />
      <circle cx={60} cy={40} r={10} {...LINE} />
      <circle cx={60} cy={40} r={0.5} fill="var(--pitch-line)" />
      {[0, 120].map((gx) => {
        const dir = gx === 0 ? 1 : -1;
        return (
          <g key={gx}>
            <rect x={gx === 0 ? 0 : 102} y={18} width={18} height={44} {...LINE} />
            <rect x={gx === 0 ? 0 : 114} y={30} width={6} height={20} {...LINE} />
            <circle cx={gx + dir * 12} cy={40} r={0.5} fill="var(--pitch-line)" />
            <path d={`M ${gx + dir * 18} 32 A 10 10 0 0 ${gx === 0 ? 1 : 0} ${gx + dir * 18} 48`} {...LINE} />
          </g>
        );
      })}
    </g>
  );
}

const surname = (name: string) => {
  const parts = name.split(" ");
  return parts.length > 1 ? parts.slice(1).join(" ") : name;
};

export function PassNetwork({ nodes, links }: { nodes: NetworkNode[]; links: { a: string; b: string; passes: number }[] }) {
  const [hover, setHover] = useState<string | null>(null);
  const t = useT().pitch;
  const byName = new Map(nodes.map((n) => [n.name, n]));
  const maxPasses = Math.max(...links.map((l) => l.passes), 1);
  const maxNode = Math.max(...nodes.map((n) => n.passes), 1);
  const visible = links.filter((l) => byName.has(l.a) && byName.has(l.b));
  const active = hover ? visible.filter((l) => l.a === hover || l.b === hover) : [];

  return (
    <div className="relative">
      <svg viewBox="-2 -2 124 84" className="w-full" role="img" aria-label="Passing network on the pitch">
        <FullPitchLines />
        {visible.map((l) => {
          const a = byName.get(l.a)!;
          const b = byName.get(l.b)!;
          const on = !hover || l.a === hover || l.b === hover;
          return (
            <line
              key={`${l.a}-${l.b}`}
              x1={a.x}
              y1={a.y}
              x2={b.x}
              y2={b.y}
              stroke="var(--series-1)"
              strokeLinecap="round"
              strokeWidth={0.25 + (1.9 * l.passes) / maxPasses}
              opacity={on ? 0.25 + (0.6 * l.passes) / maxPasses : 0.06}
            />
          );
        })}
        {nodes.map((n) => {
          const r = 1.6 + (2 * n.passes) / maxNode;
          const dim = hover && hover !== n.name && !active.some((l) => l.a === n.name || l.b === n.name);
          return (
            <g
              key={n.player_id}
              onMouseEnter={() => setHover(n.name)}
              onMouseLeave={() => setHover(null)}
              opacity={dim ? 0.35 : 1}
              className="cursor-default"
            >
              <circle cx={n.x} cy={n.y} r={r + 2.5} fill="transparent" />
              <circle cx={n.x} cy={n.y} r={r} fill="var(--series-1)" stroke="var(--surface)" strokeWidth={0.5} />
              <text
                x={n.x}
                y={n.y + r + 2.6}
                textAnchor="middle"
                fontSize={2.3}
                fill="var(--ink)"
                fontWeight={500}
                stroke="var(--pitch)"
                strokeWidth={0.7}
                paintOrder="stroke"
              >
                {surname(n.name)}
              </text>
            </g>
          );
        })}
      </svg>
      <div className="mt-2 min-h-[20px] text-[13px] text-ink-2">
        {hover ? (
          <>
            <span className="font-medium text-ink">{hover}</span>:{" "}
            {active
              .sort((x, y) => y.passes - x.passes)
              .slice(0, 3)
              .map((l) => `${surname(l.a === hover ? l.b : l.a)} ${l.passes}`)
              .join(" · ")}{" "}
            {t.bothWays}
          </>
        ) : (
          t.networkLegend
        )}
      </div>
      <h3 className="mt-5 mb-2 text-[12px] font-medium uppercase tracking-wide text-muted">{t.strongest}</h3>
      <ol className="grid gap-x-6 gap-y-1.5 text-[13px] sm:grid-cols-2">
        {[...visible]
          .sort((x, y) => y.passes - x.passes)
          .slice(0, 6)
          .map((l, i) => (
            <li key={`${l.a}-${l.b}`} className="flex items-baseline gap-2">
              <span className="tabular w-4 text-muted">{i + 1}</span>
              <span className="truncate">
                {surname(l.a)} ↔ {surname(l.b)}
              </span>
              <span className="tabular ml-auto font-medium">{l.passes}</span>
            </li>
          ))}
      </ol>
    </div>
  );
}

/** Attacking half, turned so the goal is at the top. */
export function ShotMap({ shots }: { shots: Shot[] }) {
  const [hover, setHover] = useState<number | null>(null);
  const t = useT().pitch;
  const pt = (s: Shot) => ({ px: s.y, py: 120 - s.x });
  const h = hover != null ? shots[hover] : null;
  const goals = shots.filter((s) => s.is_goal).length;
  const xg = shots.reduce((t, s) => t + s.xg, 0);

  return (
    <div>
      <svg viewBox="-2 -2 84 50" className="w-full" role="img" aria-label={`Shot map: ${shots.length} shots, ${goals} goals`}>
        <rect x={0} y={0} width={80} height={48} fill="var(--pitch)" />
        <rect x={0} y={0} width={80} height={60} {...LINE} />
        <rect x={18} y={0} width={44} height={18} {...LINE} />
        <rect x={30} y={0} width={20} height={6} {...LINE} />
        <rect x={36} y={-1.2} width={8} height={1.2} fill="var(--pitch-line)" />
        <circle cx={40} cy={12} r={0.5} fill="var(--pitch-line)" />
        <path d="M 32 18 A 10 10 0 0 0 48 18" {...LINE} />
        {shots
          .map((s, i) => ({ s, i }))
          .sort((a, b) => b.s.xg - a.s.xg)
          .map(({ s, i }) => {
            const { px, py } = pt(s);
            if (py > 48) return null;
            const r = 0.45 + Math.sqrt(s.xg) * 2;
            return (
              <g key={i} onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(null)}>
                <circle cx={px} cy={py} r={r + 1.2} fill="transparent" />
                <circle
                  cx={px}
                  cy={py}
                  r={r}
                  fill={s.is_goal ? "var(--series-2)" : "transparent"}
                  stroke={s.is_goal ? "var(--surface)" : "var(--ink-2)"}
                  strokeWidth={s.is_goal ? 0.4 : 0.3}
                  opacity={hover == null || hover === i ? 0.95 : 0.35}
                />
              </g>
            );
          })}
      </svg>
      <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-[13px] text-ink-2">
        <span className="flex items-center gap-3">
          <span className="flex items-center gap-1.5">
            <svg width="10" height="10"><circle cx="5" cy="5" r="4" fill="var(--series-2)" /></svg> {t.goal}
          </span>
          <span className="flex items-center gap-1.5">
            <svg width="10" height="10"><circle cx="5" cy="5" r="3.6" fill="none" stroke="var(--ink-2)" /></svg> {t.noGoal}
          </span>
          <span>{t.sizeXg}</span>
        </span>
        <span className="tabular">
          {h
            ? `${h.minute}' · ${h.outcome} · xG ${h.xg.toFixed(2)} · ${h.body_part}${h.shot_type !== "Open Play" ? ` · ${h.shot_type}` : ""}`
            : t.shotsSummary(shots.length, goals, xg.toFixed(1))}
        </span>
      </div>
    </div>
  );
}
