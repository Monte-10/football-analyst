import { X } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";
import { useCompare, type SeasonStats } from "../api";
import { useNames, useT } from "../i18n";
import { PlayerPicker } from "../components/PlayerSearch";
import { Card, ErrorBox, fmt, Loading, PageHeader, Td, Th } from "../components/ui";

const METRICS: { key: keyof SeasonStats; digits: number; best?: boolean }[] = [
  { key: "minutes", digits: 0 },
  { key: "goals", digits: 0, best: true },
  { key: "assists", digits: 0, best: true },
  { key: "xg", digits: 1, best: true },
  { key: "xa", digits: 1, best: true },
  { key: "goals_per90", digits: 2, best: true },
  { key: "non_penalty_xg_per90", digits: 2, best: true },
  { key: "xa_per90", digits: 2, best: true },
  { key: "npxg_plus_xa_per90", digits: 2, best: true },
  { key: "shots_per90", digits: 2, best: true },
  { key: "key_passes_per90", digits: 2, best: true },
  { key: "passes_per90", digits: 1, best: true },
  { key: "pass_completion_pct", digits: 1, best: true },
];

export function ComparePage() {
  const [params, setParams] = useSearchParams();
  const ids = (params.get("ids") ?? "").split(",").filter(Boolean).map(Number);
  const setIds = (next: number[]) => setParams(next.length ? { ids: next.join(",") } : {});
  const { data, error, isLoading } = useCompare(ids);
  const t = useT();
  const c = t.compare;
  const n = useNames();

  return (
    <>
      <PageHeader eyebrow={c.eyebrow} title={c.title} />
      <div className="mb-4 flex flex-wrap items-center gap-3">
        {ids.length < 4 && <PlayerPicker exclude={ids} onPick={(p) => setIds([...ids, p.player_id])} />}
        <span className="text-[13px] text-ink-2">
          {ids.length < 2 ? c.pickMore(2 - ids.length) : c.fairer}
        </span>
      </div>
      {ids.length >= 2 &&
        (error ? (
          <ErrorBox error={error} />
        ) : isLoading || !data ? (
          <Loading />
        ) : (
          <Card>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[560px] text-[14px]">
                <thead>
                  <tr>
                    <Th />
                    {data.map((p) => (
                      <Th key={p.player_id} right>
                        <span className="inline-flex items-center gap-1">
                          <Link to={`/players/${p.player_id}`} className="text-[14px] font-semibold text-ink hover:text-accent">
                            {p.player_name}
                          </Link>
                          <button aria-label={c.remove(p.player_name)} onClick={() => setIds(ids.filter((i) => i !== p.player_id))}>
                            <X className="h-3.5 w-3.5 hover:text-critical" />
                          </button>
                        </span>
                        <div className="font-normal">
                          {n.team(p.team)} · {n.position(p.position)}
                        </div>
                      </Th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {METRICS.map((m) => {
                    const values = data.map((p) => Number(p[m.key] ?? 0));
                    const max = Math.max(...values);
                    return (
                      <tr key={m.key}>
                        <Td className="text-ink-2">{t.metrics[m.key]}</Td>
                        {data.map((p, i) => {
                          const top = m.best && values[i] === max && values.filter((v) => v === max).length < values.length;
                          return (
                            <Td key={p.player_id} right>
                              <div className="flex items-center justify-end gap-2">
                                <div className="hidden h-1.5 w-16 rounded-full bg-surface-2 sm:block">
                                  <div
                                    className="h-1.5 rounded-full"
                                    style={{ width: `${max ? (100 * values[i]) / max : 0}%`, background: top ? "var(--series-1)" : "var(--axis)" }}
                                  />
                                </div>
                                <span className={`w-14 ${top ? "font-semibold" : ""}`}>{m.digits ? values[i].toFixed(m.digits) : fmt.int(values[i])}</span>
                              </div>
                            </Td>
                          );
                        })}
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            <p className="mt-3 text-[12px] text-muted">{c.note}</p>
          </Card>
        ))}
    </>
  );
}
