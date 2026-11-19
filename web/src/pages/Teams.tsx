import { useOverview } from "../api";
import { useT } from "../i18n";
import { LeagueTable } from "../components/LeagueTable";
import { Card, ErrorBox, Loading, PageHeader } from "../components/ui";

export function TeamsPage() {
  const { data, error, isLoading } = useOverview();
  const t = useT();
  if (isLoading) return <Loading />;
  if (error || !data) return <ErrorBox error={error} />;
  return (
    <>
      <PageHeader eyebrow={t.season} title={t.teams.title} />
      <Card subtitle={t.teams.hint}>
        <LeagueTable rows={data.table} />
      </Card>
    </>
  );
}
