import { GitCompareArrows } from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { usePlayer } from "../api";
import { useNames, useT } from "../i18n";
import { FormChart, PercentileBars } from "../components/charts";
import { ShotMap } from "../components/Pitch";
import { Card, ErrorBox, fmt, Loading, PageHeader, StatTile, Td, Th } from "../components/ui";

export function PlayerPage() {
  const id = Number(useParams().id);
  const { data, error, isLoading } = usePlayer(id);
  const t = useT();
  const c = t.player;
  const n = useNames();
  if (isLoading) return <Loading />;
  if (error || !data) return <ErrorBox error={error} />;
  const p = data.player;
  const peers = c.groups[p.position_group ?? ""] ?? c.peersFallback;

  return (
    <>
      <PageHeader
        eyebrow={
          <>
            <Link to={`/teams/${encodeURIComponent(p.team)}`} className="hover:text-accent">
              {n.team(p.team)}
            </Link>{" "}
            · {n.position(p.position)} · {p.country}
          </>
        }
        title={p.player_name}
      >
        <Link
          to={`/compare?ids=${p.player_id}`}
          className="flex items-center gap-1.5 rounded-lg border border-line px-3 py-1.5 text-[13px] hover:border-accent hover:text-accent"
        >
          <GitCompareArrows className="h-4 w-4" /> {c.compare}
        </Link>
      </PageHeader>
      {data.stints.length > 1 && (
        <p className="-mt-3 mb-4 text-[13px] text-ink-2">
          {c.playedFor(data.stints.map((s) => n.team(s.team)).join(" / "), n.team(p.team))}
        </p>
      )}

      <div className="mb-6 grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <StatTile label={t.common.minutes} value={fmt.int(p.minutes)} hint={c.matchesStarts(p.matches_played, p.starts)} />
        <StatTile label={t.common.goals} value={p.goals} hint={c.nonPenalty(p.non_penalty_goals)} />
        <StatTile label={t.common.assists} value={p.assists} hint={c.keyPasses(p.key_passes)} />
        <StatTile label="xG" value={p.xg.toFixed(1)} hint={`${p.xg_per90.toFixed(2)} ${t.common.per90}`} />
        <StatTile label="xA" value={p.xa.toFixed(1)} hint={`${p.xa_per90.toFixed(2)} ${t.common.per90}`} />
        <StatTile label={c.passCompletion} value={fmt.pct(p.pass_completion_pct)} hint={c.passes(fmt.int(p.passes))} />
      </div>

      <div className="mb-6 grid gap-6 xl:grid-cols-2">
        <Card
          title={c.percentiles(peers)}
          subtitle={c.percentilesHint(data.percentiles.peers, peers, data.percentiles.min_minutes)}
        >
          <PercentileBars metrics={data.percentiles.metrics} />
        </Card>
        <Card title={c.shotMap} subtitle={c.shotMapHint}>
          {data.shots.length ? <ShotMap shots={data.shots} /> : <p className="text-[14px] text-ink-2">{c.noShots}</p>}
        </Card>
      </div>

      <div className="grid gap-6 xl:grid-cols-[1.4fr_1fr]">
        <Card id="form" title={c.form} subtitle={c.formHint}>
          <FormChart form={data.form} />
        </Card>
        <Card title={c.partners} subtitle={c.partnersHint(p.player_name)}>
          <table className="w-full text-[14px]">
            <thead>
              <tr>
                <Th>{c.teammate}</Th>
                <Th right>{c.bothWays}</Th>
                <Th right>{c.sent}</Th>
                <Th right>{c.received}</Th>
              </tr>
            </thead>
            <tbody>
              {data.partners.map((m) => (
                <tr key={m.player_id}>
                  <Td>
                    <Link to={`/players/${m.player_id}`} className="hover:text-accent">
                      {m.player_name}
                    </Link>
                  </Td>
                  <Td right className="font-medium">{m.passes}</Td>
                  <Td right>{m.passes_to}</Td>
                  <Td right>{m.passes_from}</Td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      </div>
    </>
  );
}
