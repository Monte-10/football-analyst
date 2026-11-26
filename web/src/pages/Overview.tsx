import { ArrowRight } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { useOverview, type Leader } from "../api";
import { useNames, useT } from "../i18n";
import { LeagueTable } from "../components/LeagueTable";
import { TeamMap } from "../components/TeamMap";
import { Card, ErrorBox, fmt, Loading, PageHeader, StatTile } from "../components/ui";

function Leaders({ title, rows, digits = 0 }: { title: string; rows: Leader[]; digits?: number }) {
  const n = useNames();
  return (
    <Card title={title} className="p-4">
      <ol className="space-y-1.5 text-[14px]">
        {rows.map((r, i) => (
          <li key={r.player_id} className="flex items-baseline gap-2">
            <span className="tabular w-4 text-muted">{i + 1}</span>
            <Link to={`/players/${r.player_id}`} className="truncate hover:text-accent">
              {r.player_name}
            </Link>
            <span className="truncate text-[12px] text-muted">{n.team(r.team)}</span>
            <span className="tabular ml-auto font-medium">{digits ? r.value.toFixed(digits) : r.value}</span>
          </li>
        ))}
      </ol>
    </Card>
  );
}

export function OverviewPage() {
  const { data, error, isLoading } = useOverview();
  const navigate = useNavigate();
  const t = useT();
  const n = useNames();
  if (isLoading) return <Loading />;
  if (error || !data) return <ErrorBox error={error} />;
  const champion = data.table[0];

  return (
    <>
      <PageHeader eyebrow={t.season} title={t.overview.title} />
      <div className="mb-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatTile label={t.overview.champion} value={n.team(champion.team)} hint={t.overview.points(champion.points)} />
        <StatTile label={t.common.matches} value={fmt.int(data.totals.matches)} hint={t.overview.matchesHint} />
        <StatTile label={t.common.goals} value={fmt.int(data.totals.goals)} hint={t.overview.goalsHint((data.totals.goals / data.totals.matches).toFixed(2))} />
        <StatTile label={t.overview.events} value={`${(data.totals.events / 1e6).toFixed(2)}M`} hint={t.overview.eventsHint} />
      </div>

      <Card className="mb-6" title={t.overview.mapTitle} subtitle={t.overview.mapHint}>
        <TeamMap rows={data.table} />
      </Card>

      <section className="card mb-6 flex flex-col gap-3 p-5">
        <div>
          <h2 className="text-[15px] font-semibold">{t.overview.askTitle}</h2>
          <p className="text-[13px] text-ink-2">{t.overview.askHint}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          {t.ask.examples.slice(0, 3).map((q) => (
            <button
              key={q}
              onClick={() => navigate(`/ask?q=${encodeURIComponent(q)}`)}
              className="rounded-full border border-line px-3 py-1 text-[13px] text-ink-2 hover:border-accent hover:text-accent"
            >
              {q}
            </button>
          ))}
        </div>
      </section>

      <div className="grid gap-6 xl:grid-cols-[1fr_340px]">
        <Card title={t.overview.table} subtitle={t.overview.tableHint} action={<Link to="/teams" className="flex items-center gap-1 text-[13px] text-accent">{t.nav.teams} <ArrowRight className="h-3.5 w-3.5" /></Link>}>
          <LeagueTable rows={data.table} />
        </Card>
        <div className="grid content-start gap-4">
          <Leaders title={t.common.goals} rows={data.leaders.goals} />
          <Leaders title={t.common.assists} rows={data.leaders.assists} />
          <Leaders title={t.overview.leadersXg} rows={data.leaders.xg} digits={1} />
          <Leaders title={t.overview.leadersNpxgxa} rows={data.leaders.npxg_plus_xa_per90} digits={2} />
        </div>
      </div>
    </>
  );
}
