import type { ReactNode } from "react";
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { Player, TeamMatch } from "../api";
import { useT } from "../i18n";
import { useDateFmt } from "./ui";

const AXIS = { stroke: "var(--axis)", tick: { fill: "var(--muted)", fontSize: 12 }, tickLine: false };

function TooltipBox({ children }: { children: ReactNode }) {
  return <div className="card px-3 py-2 text-[12px] shadow-lg">{children}</div>;
}

export function Legend({ items }: { items: { label: string; color: string }[] }) {
  return (
    <div className="mb-2 flex flex-wrap gap-4 text-[12px] text-ink-2">
      {items.map((i) => (
        <span key={i.label} className="flex items-center gap-1.5">
          <span className="inline-block h-0.5 w-4 rounded" style={{ background: i.color }} />
          {i.label}
        </span>
      ))}
    </div>
  );
}

const rolling = (values: number[], n: number) =>
  values.map((_, i) => {
    const w = values.slice(Math.max(0, i - n + 1), i + 1);
    return +(w.reduce((a, b) => a + b, 0) / w.length).toFixed(2);
  });

export function XgTrend({ matches }: { matches: TeamMatch[] }) {
  const t = useT().charts;
  const f = rolling(matches.map((m) => m.xg_for), 5);
  const a = rolling(matches.map((m) => m.xg_against), 5);
  const rows = matches.map((m, i) => ({ ...m, for5: f[i], against5: a[i] }));
  return (
    <div>
      <Legend
        items={[
          { label: t.xgFor5, color: "var(--series-1)" },
          { label: t.xgAgainst5, color: "var(--series-2)" },
        ]}
      />
      <ResponsiveContainer width="100%" height={220}>
        <LineChart data={rows} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
          <CartesianGrid vertical={false} stroke="var(--grid)" />
          <XAxis dataKey="matchweek" {...AXIS} interval={4} />
          <YAxis {...AXIS} axisLine={false} width={36} domain={[0, "auto"]} tickCount={5} tickFormatter={(v: number) => v.toFixed(1)} />
          <Tooltip
            cursor={{ stroke: "var(--axis)" }}
            content={({ active, payload }) => {
              const m = payload?.[0]?.payload as (typeof rows)[number] | undefined;
              if (!active || !m) return null;
              return (
                <TooltipBox>
                  <div className="font-medium">
                    {t.mw}{m.matchweek} · {m.home ? t.vs : t.at} {m.opponent} · {m.goals_for}–{m.goals_against}
                  </div>
                  <div className="tabular text-ink-2">
                    xG {m.xg_for.toFixed(2)} – {m.xg_against.toFixed(2)} · {t.avg5} {m.for5} – {m.against5}
                  </div>
                </TooltipBox>
              );
            }}
          />
          <Line isAnimationActive={false} dataKey="for5" stroke="var(--series-1)" strokeWidth={2} dot={false} activeDot={{ r: 4, strokeWidth: 2, stroke: "var(--surface)" }} />
          <Line isAnimationActive={false} dataKey="against5" stroke="var(--series-2)" strokeWidth={2} dot={false} activeDot={{ r: 4, strokeWidth: 2, stroke: "var(--surface)" }} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

export function FormChart({ form }: { form: Player["form"] }) {
  const t = useT().charts;
  const date = useDateFmt();
  const season = form[0]?.season_npxg_plus_xa_per90 ?? 0;
  return (
    <ResponsiveContainer width="100%" height={220}>
      <LineChart data={form} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
        <CartesianGrid vertical={false} stroke="var(--grid)" />
        <XAxis dataKey="match_date" {...AXIS} tickFormatter={date} minTickGap={40} />
        <YAxis {...AXIS} axisLine={false} width={36} domain={[0, "auto"]} tickCount={5} tickFormatter={(v: number) => v.toFixed(1)} />
        <ReferenceLine
          y={season}
          stroke="var(--muted)"
          label={{ value: `${t.seasonAvg} ${season.toFixed(2)}`, position: "insideTopRight", fill: "var(--muted)", fontSize: 11 }}
        />
        <Tooltip
          cursor={{ stroke: "var(--axis)" }}
          content={({ active, payload }) => {
            const m = payload?.[0]?.payload as Player["form"][number] | undefined;
            if (!active || !m) return null;
            return (
              <TooltipBox>
                <div className="font-medium">
                  {date(m.match_date)} · {t.mw}{m.matchweek} · {t.vs} {m.opponent}
                </div>
                <div className="tabular text-ink-2">
                  {Math.round(m.minutes)}' · {m.goals} G · {m.assists} A · xG {m.xg} · xA {m.xa}
                </div>
                <div className="tabular">{t.last5}: {m.last5_npxg_plus_xa_per90.toFixed(2)} npxG+xA /90</div>
              </TooltipBox>
            );
          }}
        />
        <Line
          isAnimationActive={false}
          dataKey="last5_npxg_plus_xa_per90"
          stroke="var(--series-1)"
          strokeWidth={2}
          dot={false}
          activeDot={{ r: 4, strokeWidth: 2, stroke: "var(--surface)" }}
        />
      </LineChart>
    </ResponsiveContainer>
  );
}

export function PercentileBars({ metrics }: { metrics: Player["percentiles"]["metrics"] }) {
  const labels = useT().metrics;
  return (
    <div className="space-y-2.5">
      {metrics.map((m) => (
        <div key={m.metric} className="grid grid-cols-[150px_1fr_72px] items-center gap-3 text-[13px]">
          <span className="text-ink-2">{labels[m.metric] ?? m.label}</span>
          <div className="relative h-2.5 rounded-full bg-surface-2" title={`Percentile ${m.percentile ?? "–"}`}>
            <div
              className="absolute inset-y-0 left-0 rounded-full"
              style={{ width: `${m.percentile ?? 0}%`, background: "var(--seq-450)" }}
            />
          </div>
          <span className="tabular text-right">
            <span className="font-medium">{m.percentile ?? "–"}</span>
            <span className="text-muted"> · {m.value == null ? "–" : +m.value.toFixed(2)}</span>
          </span>
        </div>
      ))}
    </div>
  );
}

export function RatioBar({ passed, total }: { passed: number; total: number }) {
  const pct = total ? (100 * passed) / total : 0;
  const tone = pct >= 90 ? "var(--good)" : pct >= 70 ? "var(--warning)" : "var(--critical)";
  return (
    <div className="flex items-center gap-2">
      <div className="h-2 flex-1 rounded-full bg-surface-2">
        <div className="h-2 rounded-full" style={{ width: `${pct}%`, background: tone }} />
      </div>
      <span className="tabular w-24 shrink-0 text-right text-[12px]">
        {pct.toFixed(0)}% <span className="text-muted">({passed}/{total})</span>
      </span>
    </div>
  );
}
