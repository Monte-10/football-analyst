import { MessageSquareText } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useBestXi, useFit, type FitCandidate } from "../api";
import { PlayerPicker } from "../components/PlayerSearch";
import { BestXiPitch, ReceptionZones, XiTable } from "../components/ScenarioPitch";
import { Card, ErrorBox, fmt, Loading, PageHeader, Td, Th } from "../components/ui";
import { useNames, useT } from "../i18n";

const FORMATIONS = ["4-3-3", "4-4-2", "3-5-2"];
const CRITERIA = ["balanced", "goals", "assists", "xg", "npxg_plus_xa_per90", "key_passes_per90"];
const MINUTES = [900, 1500, 2000];
const GROUPS = ["", "midfielder", "full_back", "forward", "center_back"];
const MESSI = { id: 5503, name: "Lionel Messi" };

function Select({ label, value, onChange, options }: { label: string; value: string; onChange: (v: string) => void; options: { value: string; label: string }[] }) {
  return (
    <label className="flex flex-col gap-1 text-[12px] text-ink-2">
      {label}
      <select value={value} onChange={(e) => onChange(e.target.value)} className="rounded-lg border border-line bg-surface px-2.5 py-1.5 text-[14px] text-ink">
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </label>
  );
}

function CandidateRows({ rows, max, muted = false }: { rows: FitCandidate[]; max: number; muted?: boolean }) {
  const n = useNames();
  return (
    <>
      {rows.map((r) => (
        <tr key={r.player_id} className={muted ? "text-ink-2" : ""}>
          <Td>
            <Link to={`/players/${r.player_id}`} className={`hover:text-accent ${muted ? "" : "font-medium"}`}>
              {r.player_name}
            </Link>
            <div className="text-[12px] text-muted">
              {n.team(r.team)} · {n.position(r.position)}
            </div>
          </Td>
          <Td right>
            <div className="flex items-center justify-end gap-2">
              <div className="hidden h-1.5 w-20 rounded-full bg-surface-2 sm:block">
                <div className="h-1.5 rounded-full" style={{ width: `${(100 * r.fit_per90) / max}%`, background: muted ? "var(--axis)" : "var(--series-1)" }} />
              </div>
              <span className="w-10">{r.fit_per90.toFixed(2)}</span>
            </div>
          </Td>
          <Td right>{fmt.pct(r.fit_share_pct)}</Td>
          <Td right>{fmt.int(r.minutes)}</Td>
        </tr>
      ))}
    </>
  );
}

export function ScenariosPage() {
  const t = useT();
  const c = t.scenarios;
  const navigate = useNavigate();
  const [formation, setFormation] = useState("4-3-3");
  const [criterion, setCriterion] = useState("goals");
  const [minMinutes, setMinMinutes] = useState(1500);
  const [star, setStar] = useState(MESSI);
  const [group, setGroup] = useState("midfielder");
  const xi = useBestXi(criterion, formation, minMinutes);
  const fit = useFit(star.id, group);
  const fitMax = Math.max(...[...(fit.data?.candidates ?? []), ...(fit.data?.current_teammates ?? [])].map((r) => r.fit_per90), 0.01);

  return (
    <>
      <PageHeader eyebrow={c.eyebrow} title={c.title} />

      <section className="card mb-6 p-5">
        <h2 className="mb-3 flex items-center gap-2 text-[15px] font-semibold">
          <MessageSquareText className="h-4 w-4 text-accent" /> {c.askTitle}
        </h2>
        <div className="flex flex-wrap gap-2">
          {c.examples.map((q) => (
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

      <Card className="mb-6" title={c.xiTitle} subtitle={c.xiHint}>
        <div className="mb-4 flex flex-wrap gap-3">
          <Select label={c.formation} value={formation} onChange={setFormation} options={FORMATIONS.map((f) => ({ value: f, label: f }))} />
          <Select label={c.criterion} value={criterion} onChange={setCriterion} options={CRITERIA.map((k) => ({ value: k, label: c.criteria[k] }))} />
          <Select
            label={c.minMinutes}
            value={String(minMinutes)}
            onChange={(v) => setMinMinutes(Number(v))}
            options={MINUTES.map((m) => ({ value: String(m), label: `${m}'` }))}
          />
        </div>
        {xi.error ? (
          <ErrorBox error={xi.error} />
        ) : !xi.data ? (
          <Loading />
        ) : (
          <div className="grid gap-6 lg:grid-cols-[minmax(0,420px)_1fr]">
            <BestXiPitch xi={xi.data} />
            <div>
              <XiTable xi={xi.data} />
              <p className="mt-3 text-[12px] text-muted">{c.defensiveNote}</p>
            </div>
          </div>
        )}
      </Card>

      <Card id="fit" title={c.fitTitle} subtitle={c.fitHint}>
        <div className="mb-4 flex flex-wrap items-end gap-3">
          <div className="flex flex-col gap-1 text-[12px] text-ink-2">
            {c.around}
            <div className="flex items-center gap-2">
              <span className="rounded-lg bg-accent-soft px-2.5 py-1.5 text-[14px] font-medium text-accent">{star.name}</span>
              <div className="w-64">
                <PlayerPicker onPick={(p) => setStar({ id: p.player_id, name: p.player_name })} exclude={[star.id]} />
              </div>
            </div>
          </div>
          <Select label={c.group} value={group} onChange={setGroup} options={GROUPS.map((g) => ({ value: g, label: g ? c.groups[g] : c.allPositions }))} />
        </div>
        {fit.error ? (
          <ErrorBox error={fit.error} />
        ) : !fit.data ? (
          <Loading />
        ) : (
          <div className="grid gap-6 xl:grid-cols-[1fr_1.2fr]">
            <div>
              <h3 className="text-[14px] font-medium">{c.zonesTitle(fit.data.player.player_name)}</h3>
              <p className="mb-2 text-[12px] text-ink-2">{c.zonesHint}</p>
              <ReceptionZones fit={fit.data} />
              <p className="mt-3 text-[12px] text-muted">{c.estimate}</p>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[480px] text-[14px]">
                <thead>
                  <tr>
                    <Th>{c.candidates}</Th>
                    <Th right>{c.fitPer90}</Th>
                    <Th right>{c.fitShare}</Th>
                    <Th right>{t.common.minutes}</Th>
                  </tr>
                </thead>
                <tbody>
                  <CandidateRows rows={fit.data.candidates} max={fitMax} />
                  <tr>
                    <td colSpan={4} className="pt-4 pb-1 text-[12px] font-medium text-muted">
                      {c.reference}
                    </td>
                  </tr>
                  <CandidateRows rows={fit.data.current_teammates} max={fitMax} muted />
                </tbody>
              </table>
            </div>
          </div>
        )}
      </Card>
    </>
  );
}
