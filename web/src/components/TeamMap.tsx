import { useState } from "react";
import { useNavigate } from "react-router-dom";
import type { TableRow } from "../api";
import { useNames, useT } from "../i18n";

const SHORT: Record<string, string> = {
  Barcelona: "BAR", "Real Madrid": "RMA", "Atlético Madrid": "ATM", Villarreal: "VIL", "Athletic Club": "ATH",
  "Celta Vigo": "CEL", Sevilla: "SEV", Málaga: "MAL", "Real Sociedad": "RSO", "Real Betis": "BET",
  "Las Palmas": "LPA", Valencia: "VAL", Eibar: "EIB", Espanyol: "ESP", "RC Deportivo La Coruña": "DEP",
  Granada: "GRA", "Sporting Gijón": "SPO", "Rayo Vallecano": "RAY", Getafe: "GET", "Levante UD": "LEV",
};  // prettier-ignore

const W = 1000, H = 380;
const M = { left: 56, right: 20, top: 24, bottom: 44 };
const X = { min: 0.8, max: 2.6, ticks: [1, 1.5, 2, 2.5] };
const Y = { min: 0.5, max: 1.8, ticks: [0.6, 0.9, 1.2, 1.5, 1.8] }; // drawn reversed: fewer conceded is up
const LABEL_W = 30, LABEL_H = 12;

const sx = (v: number) => M.left + ((v - X.min) / (X.max - X.min)) * (W - M.left - M.right);
const sy = (v: number) => M.top + ((v - Y.min) / (Y.max - Y.min)) * (H - M.top - M.bottom);

type Box = { x: number; y: number; w: number; h: number };
const overlaps = (a: Box, b: Box) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;

/** Greedy placement: the first side of the dot that does not hit a dot or a label already placed. */
function placeLabels(points: { x: number; y: number }[]) {
  const taken: Box[] = points.map((p) => ({ x: p.x - 6, y: p.y - 6, w: 12, h: 12 }));
  const offsets = [
    [9, -6], [-9 - LABEL_W, -6], [-LABEL_W / 2, -20], [-LABEL_W / 2, 8],
    [9, -16], [9, 4], [-9 - LABEL_W, -16], [-9 - LABEL_W, 4],
  ];  // prettier-ignore
  return points.map((p) => {
    for (const [dx, dy] of offsets) {
      const box = { x: p.x + dx, y: p.y + dy, w: LABEL_W, h: LABEL_H };
      if (!taken.some((t) => overlaps(box, t))) {
        taken.push(box);
        return { x: box.x, y: box.y + LABEL_H - 2 };
      }
    }
    return { x: p.x + 9, y: p.y + 4 };
  });
}

/** xG created vs conceded per match: right is more chances, up is fewer conceded. */
export function TeamMap({ rows }: { rows: TableRow[] }) {
  const t = useT().overview;
  const n = useNames();
  const navigate = useNavigate();
  const [hover, setHover] = useState<string | null>(null);
  const data = rows
    .map((r) => ({ ...r, f: r.xg_for / r.matches, a: r.xg_against / r.matches }))
    .sort((p, q) => p.position - q.position);
  const pts = data.map((d) => ({ x: sx(d.f), y: sy(d.a) }));
  const labels = placeLabels(pts);
  const avgF = data.reduce((s, d) => s + d.f, 0) / data.length;
  const avgA = data.reduce((s, d) => s + d.a, 0) / data.length;
  const h = data.find((d) => d.team === hover);

  return (
    <div>
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label={t.mapTitle}>
        <rect x={M.left} y={M.top} width={W - M.left - M.right} height={H - M.top - M.bottom} fill="none" stroke="var(--grid)" />
        <line x1={sx(avgF)} x2={sx(avgF)} y1={M.top} y2={H - M.bottom} stroke="var(--axis)" />
        <line x1={M.left} x2={W - M.right} y1={sy(avgA)} y2={sy(avgA)} stroke="var(--axis)" />
        <text x={M.left + 8} y={M.top + 16} fontSize={12} fill="var(--muted)">
          {t.mapTopLeft}
        </text>
        <text x={W - M.right - 8} y={M.top + 16} fontSize={12} fill="var(--muted)" textAnchor="end">
          {t.mapTopRight}
        </text>
        {X.ticks.map((v) => (
          <text key={v} x={sx(v)} y={H - M.bottom + 18} fontSize={12} fill="var(--muted)" textAnchor="middle">
            {v.toFixed(1)}
          </text>
        ))}
        {Y.ticks.map((v) => (
          <text key={v} x={M.left - 8} y={sy(v) + 4} fontSize={12} fill="var(--muted)" textAnchor="end">
            {v.toFixed(1)}
          </text>
        ))}
        <text x={(M.left + W - M.right) / 2} y={H - 6} fontSize={12} fill="var(--muted)" textAnchor="middle">
          {t.mapX}
        </text>
        <text transform={`translate(14 ${(M.top + H - M.bottom) / 2}) rotate(-90)`} fontSize={12} fill="var(--muted)" textAnchor="middle">
          {t.mapY}
        </text>
        {data.map((d, i) => {
          const top4 = d.position <= 4;
          const dim = hover && hover !== d.team;
          return (
            <g
              key={d.team}
              className="cursor-pointer"
              opacity={dim ? 0.35 : 1}
              onMouseEnter={() => setHover(d.team)}
              onMouseLeave={() => setHover(null)}
              onClick={() => navigate(`/teams/${encodeURIComponent(d.team)}`)}
            >
              <circle cx={pts[i].x} cy={pts[i].y} r={11} fill="transparent" />
              <circle cx={pts[i].x} cy={pts[i].y} r={5.5} fill={top4 ? "var(--series-1)" : "var(--muted)"} stroke="var(--surface)" strokeWidth={2} />
              <text x={labels[i].x} y={labels[i].y} fontSize={11} fill="var(--ink-2)">
                {SHORT[d.team] ?? d.team}
              </text>
            </g>
          );
        })}
      </svg>
      <div className="mt-1 min-h-[20px] text-[13px] text-ink-2">
        {h && (
          <>
            <span className="font-medium text-ink">
              {h.position}. {n.team(h.team)}
            </span>{" "}
            · {h.points} pts · xG {h.f.toFixed(2)} – {h.a.toFixed(2)} {t.perMatch}
          </>
        )}
      </div>
    </div>
  );
}
