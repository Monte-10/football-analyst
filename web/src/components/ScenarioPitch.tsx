import { useState } from "react";
import { Link } from "react-router-dom";
import type { BestXi, Fit } from "../api";
import { useNames, useT } from "../i18n";

const LINE = { fill: "none", stroke: "var(--pitch-line)", strokeWidth: 0.35 } as const;

/** Vertical pitch, 80 wide × 120 long, own goal at the bottom. */
function VerticalPitch() {
  return (
    <g>
      <rect x={0} y={0} width={80} height={120} fill="var(--pitch)" />
      <rect x={0} y={0} width={80} height={120} {...LINE} />
      <line x1={0} y1={60} x2={80} y2={60} {...LINE} />
      <circle cx={40} cy={60} r={10} {...LINE} />
      {[0, 120].map((gy) => {
        const top = gy === 0;
        return (
          <g key={gy}>
            <rect x={18} y={top ? 0 : 102} width={44} height={18} {...LINE} />
            <rect x={30} y={top ? 0 : 114} width={20} height={6} {...LINE} />
            <path d={`M 32 ${top ? 18 : 102} A 10 10 0 0 ${top ? 0 : 1} 48 ${top ? 18 : 102}`} {...LINE} />
          </g>
        );
      })}
    </g>
  );
}

const shortName = (n: string) => {
  const parts = n.split(" ");
  return parts.length > 2 ? parts.slice(-1)[0] : parts.length === 2 ? parts[1] : n;
};

const fmtValue = (v: number) => (Number.isInteger(v) ? String(v) : v.toFixed(2));

export function BestXiPitch({ xi }: { xi: BestXi }) {
  const t = useT().scenarios;
  const n = useNames();
  const [hover, setHover] = useState<number | null>(null);
  const h = hover != null ? xi.slots[hover] : null;
  return (
    <div>
      <svg viewBox="-2 -2 84 124" className="mx-auto w-full max-w-[420px]" role="img" aria-label={`${xi.formation}`}>
        <VerticalPitch />
        {xi.slots.map((s, i) => {
          if (!s.player) return null;
          const cx = (80 * s.x) / 100;
          const cy = 120 - (120 * s.y) / 100;
          return (
            <g key={i} onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(null)}>
              <circle cx={cx} cy={cy} r={6} fill="transparent" />
              <circle cx={cx} cy={cy} r={3.4} fill="var(--series-1)" stroke="var(--surface)" strokeWidth={0.6} opacity={hover == null || hover === i ? 1 : 0.5} />
              <text x={cx} y={cy + 1} textAnchor="middle" fontSize={2.2} fill="#fff" fontWeight={600}>
                {t.roles[s.role] ?? s.role}
              </text>
              <text x={cx} y={cy + 6.4} textAnchor="middle" fontSize={2.7} fill="var(--ink)" fontWeight={600}>
                {shortName(s.player.player_name)}
              </text>
              <text x={cx} y={cy + 9.4} textAnchor="middle" fontSize={2.2} fill="var(--ink-2)">
                {fmtValue(s.player.value)}
              </text>
            </g>
          );
        })}
      </svg>
      <div className="mt-2 min-h-[38px] text-center text-[13px] text-ink-2">
        {h?.player ? (
          <>
            <span className="font-medium text-ink">{h.player.player_name}</span> · {n.team(h.player.team)} ·{" "}
            {h.metric.startsWith("team xG against") ? t.defensiveShort : t.criteria[xi.criterion]}: {fmtValue(h.player.value)}
            {h.alternatives.length > 0 && (
              <div>
                {t.alternatives}: {h.alternatives.map((a) => `${a.player_name} (${fmtValue(a.value)})`).join(", ")}
              </div>
            )}
          </>
        ) : null}
      </div>
    </div>
  );
}

export function XiTable({ xi }: { xi: BestXi }) {
  const t = useT().scenarios;
  const n = useNames();
  return (
    <table className="w-full text-[13px]">
      <thead>
        <tr className="text-left text-[12px] text-muted">
          <th className="border-b border-line py-1.5 font-medium">{t.slot}</th>
          <th className="border-b border-line py-1.5 font-medium" />
          <th className="border-b border-line py-1.5 text-right font-medium">{t.value}</th>
          <th className="border-b border-line py-1.5 pl-3 font-medium">{t.alternatives}</th>
        </tr>
      </thead>
      <tbody>
        {xi.slots.map((s, i) => (
          <tr key={i}>
            <td className="border-b border-line py-1.5 text-ink-2">{t.roles[s.role] ?? s.role}</td>
            <td className="border-b border-line py-1.5">
              {s.player && (
                <>
                  <Link to={`/players/${s.player.player_id}`} className="font-medium hover:text-accent">
                    {s.player.player_name}
                  </Link>{" "}
                  <span className="text-muted">{n.team(s.player.team)}</span>
                </>
              )}
            </td>
            <td className="tabular border-b border-line py-1.5 text-right">{s.player ? fmtValue(s.player.value) : "–"}</td>
            <td className="border-b border-line py-1.5 pl-3 text-ink-2">{s.alternatives.map((a) => a.player_name).join(", ")}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** 6 × 4 zones on a horizontal pitch, attacking right; darker = more receptions. */
export function ReceptionZones({ fit }: { fit: Fit }) {
  const max = Math.max(...fit.zones.map((z) => z.share), 0.01);
  return (
    <svg viewBox="-2 -2 124 84" className="w-full" role="img" aria-label="Reception zones">
      <rect x={0} y={0} width={120} height={80} fill="var(--pitch)" />
      {fit.zones.map((z) => (
        <g key={`${z.zx}-${z.zy}`}>
          <rect
            x={z.zx * 20 + 0.5}
            y={z.zy * 20 + 0.5}
            width={19}
            height={19}
            rx={1.2}
            fill="var(--series-1)"
            opacity={0.08 + (0.8 * z.share) / max}
          />
          {z.share >= 0.02 && (
            <text x={z.zx * 20 + 10} y={z.zy * 20 + 11.5} textAnchor="middle" fontSize={3.6} fontWeight={600} fill={z.share / max > 0.5 ? "#fff" : "var(--ink)"}>
              {Math.round(z.share * 100)}%
            </text>
          )}
        </g>
      ))}
      <rect x={0} y={0} width={120} height={80} {...LINE} />
      <line x1={60} y1={0} x2={60} y2={80} {...LINE} />
      <circle cx={60} cy={40} r={10} {...LINE} />
      <rect x={0} y={18} width={18} height={44} {...LINE} />
      <rect x={102} y={18} width={18} height={44} {...LINE} />
      <path d="M 116 74 L 120 76 L 116 78" fill="none" stroke="var(--muted)" strokeWidth={0.6} />
    </svg>
  );
}
