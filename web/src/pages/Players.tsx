import { useState } from "react";
import { Link } from "react-router-dom";
import { useOverview, usePlayers } from "../api";
import { useNames, useT } from "../i18n";
import { SearchInput, useDebounced } from "../components/PlayerSearch";
import { Card, ErrorBox, fmt, Loading, PageHeader, Td, Th } from "../components/ui";

export function PlayersPage() {
  const [q, setQ] = useState("");
  const [team, setTeam] = useState("");
  const debounced = useDebounced(q);
  const teams = useOverview().data?.table.map((t) => t.team).sort() ?? [];
  const { data, error, isLoading } = usePlayers(debounced, team, 100);
  const t = useT();
  const n = useNames();

  return (
    <>
      <PageHeader eyebrow={t.season} title={t.players.title} />
      <div className="mb-4 flex flex-col gap-3 sm:flex-row">
        <div className="flex-1">
          <SearchInput value={q} onChange={setQ} placeholder={t.players.search} />
        </div>
        <select
          value={team}
          onChange={(e) => setTeam(e.target.value)}
          className="rounded-lg border border-line bg-surface px-3 py-2 text-[14px]"
          aria-label={t.common.team}
        >
          <option value="">{t.players.allTeams}</option>
          {teams.map((t) => (
            <option key={t} value={t}>
              {n.team(t)}
            </option>
          ))}
        </select>
      </div>
      {error ? (
        <ErrorBox error={error} />
      ) : isLoading ? (
        <Loading />
      ) : (
        <Card>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[640px] text-[14px]">
              <thead>
                <tr>
                  <Th>{t.common.player}</Th>
                  <Th>{t.common.team}</Th>
                  <Th>{t.common.position}</Th>
                  <Th right>{t.common.minutes}</Th>
                  <Th right>{t.common.goals}</Th>
                  <Th right>{t.common.assists}</Th>
                  <Th right>xG</Th>
                </tr>
              </thead>
              <tbody>
                {data?.map((p) => (
                  <tr key={`${p.player_id}-${p.team}`} className="hover:bg-surface-2">
                    <Td>
                      <Link to={`/players/${p.player_id}`} className="font-medium hover:text-accent">
                        {p.player_name}
                      </Link>
                    </Td>
                    <Td className="text-ink-2">{n.team(p.team)}</Td>
                    <Td className="text-ink-2">{n.position(p.position)}</Td>
                    <Td right>{fmt.int(p.minutes)}</Td>
                    <Td right>{p.goals}</Td>
                    <Td right>{p.assists}</Td>
                    <Td right>{p.xg.toFixed(1)}</Td>
                  </tr>
                ))}
              </tbody>
            </table>
            {data?.length === 0 && <p className="p-4 text-[14px] text-ink-2">{t.players.none}</p>}
          </div>
        </Card>
      )}
    </>
  );
}
