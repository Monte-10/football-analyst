import { Link } from "react-router-dom";
import type { TableRow } from "../api";
import { useNames, useT } from "../i18n";
import { FormPills, fmt, Td, Th } from "./ui";

const zone = (pos: number) =>
  pos <= 4 ? "var(--series-1)" : pos <= 6 ? "var(--series-3)" : pos >= 18 ? "var(--critical)" : "transparent";

export function LeagueTable({ rows }: { rows: TableRow[] }) {
  const t = useT();
  const c = t.table;
  const n = useNames();
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[640px] text-[14px]">
        <thead>
          <tr>
            <Th>#</Th>
            <Th>{t.common.team}</Th>
            <Th right>{c.played}</Th>
            <Th right>{c.won}</Th>
            <Th right>{c.drawn}</Th>
            <Th right>{c.lost}</Th>
            <Th right>{c.gd}</Th>
            <Th right>{c.xgFor}</Th>
            <Th right>{c.xgAgainst}</Th>
            <Th>{c.last5}</Th>
            <Th right>{c.pts}</Th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.team} className="hover:bg-surface-2">
              <Td className="tabular relative w-8 text-ink-2">
                <span className="absolute inset-y-1 left-0 w-0.5 rounded" style={{ background: zone(r.position) }} />
                {r.position}
              </Td>
              <Td>
                <Link to={`/teams/${encodeURIComponent(r.team)}`} className="font-medium hover:text-accent">
                  {n.team(r.team)}
                </Link>
              </Td>
              <Td right>{r.matches}</Td>
              <Td right>{r.wins}</Td>
              <Td right>{r.draws}</Td>
              <Td right>{r.losses}</Td>
              <Td right>{fmt.signed(r.goal_difference, 0)}</Td>
              <Td right>{r.xg_for.toFixed(1)}</Td>
              <Td right>{r.xg_against.toFixed(1)}</Td>
              <Td>
                <FormPills results={r.last5} />
              </Td>
              <Td right className="font-semibold">
                {r.points}
              </Td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="mt-3 flex flex-wrap gap-4 text-[12px] text-ink-2">
        {[
          ["var(--series-1)", c.cl],
          ["var(--series-3)", c.el],
          ["var(--critical)", c.rel],
        ].map(([c, l]) => (
          <span key={l} className="flex items-center gap-1.5">
            <span className="h-3 w-0.5 rounded" style={{ background: c }} /> {l}
          </span>
        ))}
      </div>
    </div>
  );
}
