import { X } from "lucide-react";
import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useQuality, useTrace, type AgentRun, type JudgeRun } from "../api";
import { useLang, useT } from "../i18n";
import { RatioBar } from "../components/charts";
import { Badge, Card, ErrorBox, Loading, PageHeader, StatTile, Td, Th } from "../components/ui";

const runDate = (name: string) => {
  const m = /^(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})/.exec(name);
  return m ? `${m[3]}/${m[2]} ${m[4]}:${m[5]} UTC` : name;
};
const runLabel = (name: string) => name.replace(/^\d{8}-\d{4}-/, "");

function TraceDrawer({ id, onClose }: { id: string; onClose: () => void }) {
  const { data, error, isLoading } = useTrace(id);
  const t = useT().quality;
  return (
    <div className="fixed inset-0 z-30 flex justify-end bg-black/30" onClick={onClose}>
      <div className="h-full w-full max-w-xl overflow-y-auto bg-surface p-5 shadow-2xl" onClick={(e) => e.stopPropagation()}>
        <div className="mb-4 flex items-start justify-between gap-3">
          <div>
            <div className="text-[12px] text-muted">{t.trace} {id.slice(0, 12)}</div>
            <h2 className="text-[16px] font-semibold">{data?.question ?? "…"}</h2>
            <Link to={`/ask?trace=${id}`} className="text-[13px] text-accent">
              {t.openAnswer} →
            </Link>
          </div>
          <button onClick={onClose} aria-label={t.close}>
            <X className="h-5 w-5 text-ink-2" />
          </button>
        </div>
        {isLoading && <Loading />}
        {error ? <ErrorBox error={error} /> : null}
        {data && (
          <div className="space-y-4 text-[13px]">
            <div className="flex flex-wrap gap-2">
              <Badge>{data.model}</Badge>
              <Badge>{(data.total_ms / 1000).toFixed(1)} s</Badge>
              <Badge>{data.input_tokens + data.output_tokens} tokens</Badge>
              <Badge tone={data.stopped_reason === "answered" ? "good" : "neutral"}>{data.stopped_reason}</Badge>
            </div>
            <div>
              <div className="mb-1 font-medium">{t.steps}</div>
              <ol className="space-y-1">
                {data.steps.map((s, i) => (
                  <li key={i} className="flex gap-2">
                    <span className="tabular w-14 shrink-0 text-right text-muted">{(s.latency_ms / 1000).toFixed(1)} s</span>
                    <span className="w-16 shrink-0 text-ink-2">{s.kind}</span>
                    <code className="break-all">{JSON.stringify(s.detail)}</code>
                  </li>
                ))}
              </ol>
            </div>
            <div>
              <div className="mb-1 font-medium">{t.answer}</div>
              <p className="whitespace-pre-wrap rounded-lg bg-surface-2 p-3">{data.text}</p>
            </div>
            {data.queries.map((q, i) => (
              <pre key={i} className="overflow-x-auto rounded-lg bg-surface-2 p-3 text-[12px]">
                {q.sql}
              </pre>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

function QuestionGrid({ run }: { run: AgentRun }) {
  return (
    <div className="flex flex-wrap gap-1.5">
      {Object.entries(run.by_question).map(([id, r]) => {
        const all = r.passed === r.total;
        const none = r.passed === 0;
        return (
          <span
            key={id}
            title={`${id}: ${r.passed}/${r.total}`}
            className={`tabular rounded-md px-2 py-1 text-[12px] ${
              all ? "bg-surface-2 text-ink-2" : none ? "bg-[var(--critical)] text-white" : "bg-[color-mix(in_oklab,var(--warning)_35%,transparent)] text-ink"
            }`}
          >
            {id} {r.passed}/{r.total}
          </span>
        );
      })}
    </div>
  );
}

function JudgeTable({ run }: { run: JudgeRun }) {
  const t = useT().quality;
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[640px] text-[13px]">
        <thead>
          <tr>
            <Th>{t.case}</Th>
            <Th>{t.handLabel}</Th>
            <Th>{t.judgeCol}</Th>
            <Th>{t.reason}</Th>
          </tr>
        </thead>
        <tbody>
          {run.rows.map((r) => (
            <tr key={r.id}>
              <Td className="whitespace-nowrap">{r.id}</Td>
              <Td>{r.expected}</Td>
              <Td>
                {r.judged === r.expected ? <Badge tone="good">{r.judged}</Badge> : <Badge tone="critical">{r.judged ?? t.noVerdict}</Badge>}
              </Td>
              <Td className="text-ink-2">{r.reason}</Td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function QualityPage() {
  const { data, error, isLoading } = useQuality();
  const [params, setParams] = useSearchParams();
  const trace = params.get("trace");
  const [judgeIndex, setJudgeIndex] = useState<number | null>(null);
  const [runIndex, setRunIndex] = useState<number | null>(null);
  const t = useT().quality;
  const { lang } = useLang();
  if (isLoading) return <Loading />;
  if (error || !data) return <ErrorBox error={error} />;

  const runs = data.agent_runs;
  const fullRuns = [...runs].reverse().filter((r) => r.answers >= 100);
  // The default model's latest full run, unless a row of the runs table was picked.
  const main = fullRuns.find((r) => runLabel(r.name) === "local") ?? fullRuns[0] ?? runs.at(-1);
  const full = runIndex != null ? runs[runIndex] : main;
  const judges = data.judge_runs;
  const bestJudge = judges.reduce<JudgeRun | undefined>((b, j) => (!b || j.agreement / j.judged > b.agreement / b.judged ? j : b), undefined);
  const shownJudge = judges[judgeIndex ?? judges.indexOf(bestJudge!)];
  const tr = data.traces;

  return (
    <>
      <PageHeader eyebrow={t.eyebrow} title={t.title} />
      <div className="mb-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatTile
          label={t.evalSuccess}
          value={main ? `${Math.round((100 * main.passed) / main.answers)}%` : "–"}
          hint={main ? t.evalHint(main.passed, main.answers, main.repeats) : t.noRuns}
        />
        <StatTile
          label={t.bestJudge}
          value={bestJudge ? `${Math.round((100 * bestJudge.agreement) / bestJudge.judged)}%` : "–"}
          hint={bestJudge ? runLabel(bestJudge.name).replace("judge-calibration-", "") : t.notCalibrated}
        />
        <StatTile label={t.traced} value={tr.total} hint={`${Object.entries(tr.stopped_reasons).map(([k, v]) => `${v} ${k}`).join(" · ")}`} />
        <StatTile label={t.latency} value={`${tr.latency_p50_s ?? "–"} / ${tr.latency_p95_s ?? "–"} s`} hint={t.cost(tr.cost_usd.toFixed(2))} />
      </div>

      {full && (
        <div className="mb-6 grid gap-6 xl:grid-cols-[380px_1fr]">
          <Card title={t.byCategory} subtitle={`${runLabel(full.name)} · ${runDate(full.name)}`}>
            <div className="space-y-2.5">
              {Object.entries(full.by_category).map(([c, r]) => (
                <div key={c} className="grid grid-cols-[100px_1fr] items-center gap-3 text-[13px]">
                  <span className="text-ink-2">{c.replaceAll("_", " ")}</span>
                  <RatioBar passed={r.passed} total={r.total} />
                </div>
              ))}
            </div>
          </Card>
          <Card title={t.byQuestion} subtitle={t.byQuestionHint}>
            <QuestionGrid run={full} />
            {full.failures.length > 0 && (
              <details className="mt-4 text-[13px]">
                <summary className="cursor-pointer text-ink-2 hover:text-ink">{t.failed(full.failures.length)}</summary>
                <ul className="mt-2 space-y-2">
                  {full.failures.map((f, i) => (
                    <li key={i} className="rounded-lg bg-surface-2 p-3">
                      <div className="font-medium">
                        {f.id} · {t.run} {f.run} · <span className="text-critical">{f.failures.join("; ")}</span>
                      </div>
                      <div className="mt-1 line-clamp-3 text-ink-2">{f.answer || t.empty}</div>
                    </li>
                  ))}
                </ul>
              </details>
            )}
          </Card>
        </div>
      )}

      <Card className="mb-6" title={t.runs} subtitle={t.runsHint}>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[640px] text-[14px]">
            <thead>
              <tr>
                <Th>{t.runCol}</Th>
                <Th>{t.when}</Th>
                <Th right>{t.answers}</Th>
                <Th>{t.success}</Th>
                <Th right>p50 / p95</Th>
              </tr>
            </thead>
            <tbody>
              {[...runs].reverse().map((r) => (
                <tr
                  key={r.name}
                  onClick={() => setRunIndex(runs.indexOf(r))}
                  className={`cursor-pointer hover:bg-surface-2 ${r === full ? "bg-accent-soft" : ""}`}
                >
                  <Td className="font-medium">{runLabel(r.name)}</Td>
                  <Td className="text-ink-2">{runDate(r.name)}</Td>
                  <Td right>{r.answers}</Td>
                  <Td className="w-72">
                    <RatioBar passed={r.passed} total={r.answers} />
                  </Td>
                  <Td right>
                    {r.latency_p50_s} / {r.latency_p95_s} s
                  </Td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      {judges.length > 0 && (
        <Card
          id="judge"
          className="mb-6"
          title={t.judge}
          subtitle={t.judgeHint}
        >
          <div className="mb-4 overflow-x-auto">
            <table className="w-full min-w-[640px] text-[14px]">
              <thead>
                <tr>
                  <Th>{t.judgeCol}</Th>
                  <Th>{t.agreement}</Th>
                  <Th right>{t.badCaught}</Th>
                  <Th right>{t.falseAlarms}</Th>
                </tr>
              </thead>
              <tbody>
                {judges.map((j, i) => (
                  <tr
                    key={j.name}
                    onClick={() => setJudgeIndex(i)}
                    className={`cursor-pointer hover:bg-surface-2 ${j === shownJudge ? "bg-accent-soft" : ""}`}
                  >
                    <Td className="font-medium">{runLabel(j.name).replace("judge-calibration-", "")}</Td>
                    <Td className="w-72">
                      <RatioBar passed={j.agreement} total={j.judged} />
                    </Td>
                    <Td right>
                      {j.bad_caught}/{j.bad_total}
                    </Td>
                    <Td right>
                      {j.false_alarms}/{j.good_total}
                    </Td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {shownJudge && (
            <details className="text-[13px]">
              <summary className="cursor-pointer text-ink-2 hover:text-ink">{t.caseByCase} {runLabel(shownJudge.name)}</summary>
              <div className="mt-3">
                <JudgeTable run={shownJudge} />
              </div>
            </details>
          )}
        </Card>
      )}

      <Card title={t.traces} subtitle={t.tracesHint}>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[720px] text-[13px]">
            <thead>
              <tr>
                <Th>{t.when}</Th>
                <Th>{t.question}</Th>
                <Th>{t.tools}</Th>
                <Th right>{t.time}</Th>
                <Th right>{t.tokensCol}</Th>
                <Th>{t.outcome}</Th>
              </tr>
            </thead>
            <tbody>
              {tr.recent.map((r) => (
                <tr key={r.trace_id} onClick={() => setParams({ trace: r.trace_id })} className="cursor-pointer hover:bg-surface-2">
                  <Td className="whitespace-nowrap text-ink-2">{new Date(r.ts).toLocaleString(lang === "es" ? "es-ES" : "en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}</Td>
                  <Td className="max-w-[340px] truncate">{r.question}</Td>
                  <Td className="text-ink-2">{r.tools.join(", ") || "–"}</Td>
                  <Td right>{r.total_s} s</Td>
                  <Td right>{r.tokens}</Td>
                  <Td>
                    <Badge tone={r.stopped_reason === "answered" ? (r.warnings.length ? "warning" : "good") : r.stopped_reason === "out_of_scope" ? "neutral" : "critical"}>
                      {r.stopped_reason}
                      {r.warnings.length ? ` · ${t.warning}` : ""}
                    </Badge>
                  </Td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
      {trace && <TraceDrawer id={trace} onClose={() => setParams({})} />}
    </>
  );
}
