import { AlertTriangle } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { useTeam } from "../api";
import { useNames, useT } from "../i18n";
import { XgTrend } from "../components/charts";
import { PassNetwork } from "../components/Pitch";
import { Badge, Card, ErrorBox, FormPills, fmt, Loading, PageHeader, StatTile, Td, Th } from "../components/ui";

const SMALL_SAMPLE = 900;

export function TeamPage() {
  const name = decodeURIComponent(useParams().name ?? "");
  const { data, error, isLoading } = useTeam(name);
  const t = useT();
  const c = t.team;
  const n = useNames();
  if (isLoading) return <Loading />;
  if (error || !data) return <ErrorBox error={error} />;
  const s = data.season;
  const last5 = data.matches.slice(-5).map((m) => m.result).join("");

  return (
    <>
      <PageHeader eyebrow={<Link to="/teams" className="hover:text-accent">{t.nav.teams}</Link>} title={n.team(name)}>
        <div className="flex items-center gap-2 text-[13px] text-ink-2">
          {c.last5} <FormPills results={last5} />
        </div>
      </PageHeader>

      <div className="mb-6 grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <StatTile label={c.position} value={`${s.position}º`} hint={t.overview.points(s.points)} />
        <StatTile label={c.record} value={`${s.wins}-${s.draws}-${s.losses}`} hint={c.recordHint} />
        <StatTile label={t.common.goals} value={`${s.goals_for}–${s.goals_against}`} hint={c.gdHint(fmt.signed(s.goal_difference, 0))} />
        <StatTile label={c.xgFor} value={s.xg_for.toFixed(1)} hint={`${s.xg_for_per_match.toFixed(2)} ${t.common.perMatch}`} />
        <StatTile label={c.xgAgainst} value={s.xg_against.toFixed(1)} hint={`${s.xg_against_per_match.toFixed(2)} ${t.common.perMatch}`} />
        <StatTile
          label={c.goalsVsXg}
          value={fmt.signed(s.goals_for - s.xg_for)}
          hint={s.goals_for >= s.xg_for ? c.above : c.below}
        />
      </div>

      <div className="mb-6 grid gap-6 xl:grid-cols-[1.35fr_1fr]">
        <Card title={c.network} subtitle={c.networkHint}>
          <PassNetwork nodes={data.pass_network.nodes} links={data.pass_network.links} />
        </Card>
        <div className="grid content-start gap-6">
          <Card title={c.trend} subtitle={c.trendHint}>
            <XgTrend matches={data.matches} />
          </Card>
          <Card title={c.form} subtitle={c.formHint}>
            <table className="w-full text-[14px]">
              <thead>
                <tr>
                  <Th>{t.common.player}</Th>
                  <Th right>{t.common.goals}</Th>
                  <Th right>{t.common.assists}</Th>
                  <Th right>{c.last5Col}</Th>
                  <Th right>{c.vsSeason}</Th>
                </tr>
              </thead>
              <tbody>
                {data.form.map((p) => (
                  <tr key={p.player_id}>
                    <Td>
                      <Link to={`/players/${p.player_id}`} className="hover:text-accent">
                        {p.player_name}
                      </Link>
                    </Td>
                    <Td right>{p.last5_goals}</Td>
                    <Td right>{p.last5_assists}</Td>
                    <Td right className="font-medium">{p.last5_npxg_plus_xa_per90.toFixed(2)}</Td>
                    <Td right className={p.form_vs_season >= 0 ? "text-good" : "text-critical"}>
                      {fmt.signed(p.form_vs_season, 2)}
                    </Td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        </div>
      </div>

      <Card
        id="pairs"
        className="mb-6"
        title={c.pairs}
        subtitle={c.pairsHint}
      >
        {data.centre_back_pairs.length === 0 ? (
          <p className="text-[14px] text-ink-2">{c.noPairs}</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[560px] text-[14px]">
              <thead>
                <tr>
                  <Th>{c.pair}</Th>
                  <Th right>{c.minutesTogether}</Th>
                  <Th right>{c.goalsAgainst}</Th>
                  <Th right>{c.xgAgainst90}</Th>
                  <Th right>{c.xgFor90}</Th>
                </tr>
              </thead>
              <tbody>
                {data.centre_back_pairs.map((p, i) => (
                  <tr key={`${p.player_a_name}-${p.player_b_name}`}>
                    <Td>
                      <span className="font-medium">
                        {p.player_a_name} – {p.player_b_name}
                      </span>{" "}
                      {i === 0 && <Badge tone="accent">{c.best}</Badge>}{" "}
                      {p.minutes_together < SMALL_SAMPLE && (
                        <Badge tone="warning">
                          <AlertTriangle className="h-3 w-3" /> {c.smallSample}
                        </Badge>
                      )}
                    </Td>
                    <Td right>{fmt.int(p.minutes_together)}</Td>
                    <Td right>{p.goals_against}</Td>
                    <Td right className="font-medium">{p.xg_against_per90.toFixed(2)}</Td>
                    <Td right>{p.xg_for_per90.toFixed(2)}</Td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Card title={c.squad} subtitle={c.squadHint}>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[640px] text-[14px]">
            <thead>
              <tr>
                <Th>{t.common.player}</Th>
                <Th>{t.common.position}</Th>
                <Th right>{t.common.matches}</Th>
                <Th right>{t.common.minutes}</Th>
                <Th right>{t.common.goals}</Th>
                <Th right>{t.common.assists}</Th>
                <Th right>xG</Th>
                <Th right>xA</Th>
              </tr>
            </thead>
            <tbody>
              {data.squad.map((p) => (
                <tr key={p.player_id} className="hover:bg-surface-2">
                  <Td>
                    <Link to={`/players/${p.player_id}`} className="font-medium hover:text-accent">
                      {p.player_name}
                    </Link>
                  </Td>
                  <Td className="text-ink-2">{n.position(p.position)}</Td>
                  <Td right>{p.matches_played}</Td>
                  <Td right>{fmt.int(p.minutes)}</Td>
                  <Td right>{p.goals}</Td>
                  <Td right>{p.assists}</Td>
                  <Td right>{p.xg.toFixed(1)}</Td>
                  <Td right>{p.xa.toFixed(1)}</Td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </>
  );
}
