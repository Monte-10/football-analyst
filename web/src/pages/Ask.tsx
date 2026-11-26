import { AlertTriangle, ArrowUp, BrainCircuit, CheckCircle2, ChevronRight, Database, Loader2, ShieldAlert, Wrench } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import Markdown from "react-markdown";
import { Link, useSearchParams } from "react-router-dom";
import { ask, useHealth, useTrace, type AnswerEvent, type StepEvent } from "../api";
import { useT } from "../i18n";
import { Badge, PageHeader } from "../components/ui";

interface Turn {
  question: string;
  steps: StepEvent[];
  answer?: AnswerEvent;
  error?: string;
  startedAt: number;
}

function StepRow({ step }: { step: StepEvent }) {
  const t = useT().ask;
  const d = step.detail;
  if (step.kind === "llm" && d.error) {
    return (
      <Row icon={<BrainCircuit className="h-4 w-4 text-critical" />} ms={step.latency_ms}>
        {t.modelFailed}
      </Row>
    );
  }
  if (step.kind === "llm") {
    const calls = d.tool_calls ?? [];
    return (
      <Row icon={<BrainCircuit className="h-4 w-4 text-accent" />} ms={step.latency_ms}>
        {calls.length ? <>{t.modelChose} <code>{calls.join(", ")}</code></> : t.modelWrote}
        <span className="text-muted"> · {d.input_tokens} → {d.output_tokens} {t.tokens}</span>
      </Row>
    );
  }
  if (step.kind === "tool") {
    return (
      <Row icon={<Wrench className={`h-4 w-4 ${d.error ? "text-critical" : "text-ink-2"}`} />} ms={step.latency_ms}>
        <code className="whitespace-nowrap">{d.name}</code>
        <div className="truncate text-[12px] text-muted" title={JSON.stringify(d.args)}>
          {Object.entries(d.args ?? {})
            .map(([k, v]) => `${k}: ${typeof v === "string" ? v : JSON.stringify(v)}`)
            .join(" · ")}
        </div>
        {d.error && <div className="text-critical">{t.toolError} {d.error}</div>}
      </Row>
    );
  }
  const missing = d.unsupported ?? [];
  return (
    <Row icon={missing.length ? <ShieldAlert className="h-4 w-4 text-critical" /> : <CheckCircle2 className="h-4 w-4 text-good" />}>
      {t.check} {missing.length ? <>{t.checkMissing} {missing.join(", ")}</> : t.checkOk}
    </Row>
  );
}

function Row({ icon, ms, children }: { icon: React.ReactNode; ms?: number; children: React.ReactNode }) {
  return (
    <li className="flex items-start gap-2.5 py-1 text-[13px]">
      <span className="mt-0.5">{icon}</span>
      <span className="min-w-0 flex-1 break-words">{children}</span>
      {ms != null && ms > 0 && <span className="tabular shrink-0 text-muted">{ms >= 1000 ? `${(ms / 1000).toFixed(1)} s` : `${Math.round(ms)} ms`}</span>}
    </li>
  );
}

function Elapsed({ since }: { since: number }) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 500);
    return () => clearInterval(t);
  }, []);
  return <span className="tabular">{((now - since) / 1000).toFixed(0)} s</span>;
}

function AnswerCard({ turn }: { turn: Turn }) {
  const t = useT().ask;
  const a = turn.answer;
  const running = !a && !turn.error;
  return (
    <article className="card overflow-hidden">
      <div className="border-b border-line bg-surface-2 px-5 py-3 text-[15px] font-medium">{turn.question}</div>
      <div className="grid gap-0 lg:grid-cols-[1fr_340px]">
        <div className="px-5 py-4">
          {running && (
            <div className="flex items-center gap-2 text-[14px] text-ink-2">
              <Loader2 className="h-4 w-4 animate-spin" /> {t.working} <Elapsed since={turn.startedAt} />
              <span className="text-muted">{t.slow}</span>
            </div>
          )}
          {turn.error && (
            <div className="flex items-start gap-2 text-[14px]">
              <AlertTriangle className="mt-0.5 h-4 w-4 text-critical" /> {turn.error}
            </div>
          )}
          {a && (
            <>
              <div className="prose-answer text-[15px] leading-relaxed">
                <Markdown>{a.stopped_reason === "llm_error" ? t.failedAnswer : a.text}</Markdown>
              </div>
              {a.warnings.map((w) => (
                <div key={w} className="mt-3 flex items-start gap-2 rounded-lg bg-[color-mix(in_oklab,var(--warning)_14%,transparent)] px-3 py-2 text-[13px]">
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" /> {w}
                </div>
              ))}
              {a.charts.map((c) => (
                <img key={c} src={c} alt={t.chartAlt} className="mt-4 w-full max-w-2xl rounded-lg border border-line bg-white" />
              ))}
              {a.queries.length > 0 && (
                <details className="mt-4 text-[13px]">
                  <summary className="flex cursor-pointer items-center gap-1.5 text-ink-2 hover:text-ink">
                    <Database className="h-4 w-4" /> {t.queries(a.queries.length)}
                  </summary>
                  {a.queries.map((q, i) => (
                    <div key={i} className="mt-2">
                      <pre className="overflow-x-auto rounded-lg bg-surface-2 p-3 text-[12px] leading-relaxed">{q.sql}</pre>
                      <div className="mt-1 text-muted">
                        {q.row_count} {t.rows}{q.truncated ? "+" : ""}{q.params.length ? ` · ${t.params} ${JSON.stringify(q.params)}` : ""}
                      </div>
                    </div>
                  ))}
                </details>
              )}
            </>
          )}
        </div>
        <aside className="border-t border-line px-5 py-4 lg:border-l lg:border-t-0">
          <div className="mb-1 text-[12px] font-medium uppercase tracking-wide text-muted">{t.how}</div>
          {turn.steps.length === 0 && running && <p className="text-[13px] text-ink-2">{t.waiting}</p>}
          {a?.stopped_reason === "out_of_scope" && (
            <p className="text-[13px] text-ink-2">{t.outOfScope}</p>
          )}
          <ul>
            {turn.steps.map((s, i) => (
              <StepRow key={i} step={s} />
            ))}
          </ul>
          {a && (
            <div className="mt-3 border-t border-line pt-3 text-[12px] text-ink-2">
              <div className="tabular">
                {(a.total_ms / 1000).toFixed(1)} s · {a.input_tokens + a.output_tokens} tokens · ${a.cost_usd.toFixed(4)}
              </div>
              <div className="mt-1 flex items-center gap-2">
                <Badge tone={a.stopped_reason === "answered" ? "good" : a.stopped_reason === "out_of_scope" ? "neutral" : "critical"}>{a.stopped_reason}</Badge>
                <Link to={`/quality?trace=${a.trace_id}`} className="flex items-center text-accent">
                  {t.trace} <ChevronRight className="h-3.5 w-3.5" />
                </Link>
              </div>
            </div>
          )}
        </aside>
      </div>
    </article>
  );
}

export function AskPage() {
  const [params, setParams] = useSearchParams();
  const [question, setQuestion] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const busy = turns.some((t) => !t.answer && !t.error);
  const health = useHealth().data;
  const t = useT().ask;
  const autoAsked = useRef(false);
  const traceId = params.get("trace");
  const saved = useTrace(traceId);

  const update = (i: number, fn: (t: Turn) => Turn) => setTurns((ts) => ts.map((t, j) => (j === i ? fn(t) : t)));

  const submit = async (q: string) => {
    q = q.trim();
    if (q.length < 2 || busy) return;
    setQuestion("");
    const index = turns.length;
    setTurns((ts) => [...ts, { question: q, steps: [], startedAt: Date.now() }]);
    try {
      await ask(q, (e) => {
        if (e.type === "step") update(index, (t) => ({ ...t, steps: [...t.steps, e.data] }));
        if (e.type === "answer") update(index, (t) => ({ ...t, answer: e.data }));
        if (e.type === "error") update(index, (t) => ({ ...t, error: e.data.message }));
      });
    } catch (err) {
      update(index, (t) => ({ ...t, error: err instanceof Error ? err.message : String(err) }));
    }
  };

  useEffect(() => {
    const a = saved.data;
    if (!a) return;
    const charts = a.charts.map((c) => `/api/charts/${c.split("/").pop()}`);
    setTurns([{ question: a.question, steps: a.steps, answer: { ...a, charts, trace_id: traceId! }, startedAt: 0 }]);
  }, [saved.data, traceId]);

  useEffect(() => {
    const q = params.get("q");
    if (q && !autoAsked.current) {
      autoAsked.current = true;
      setParams({}, { replace: true });
      void submit(q);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <>
      <PageHeader eyebrow={t.eyebrow} title={t.title} />
      {health && !health.model_reachable && (
        <div className="card mb-4 flex items-start gap-2 p-3 text-[14px]">
          <AlertTriangle className="mt-0.5 h-4 w-4 text-warning" />
          <div>{t.offline}</div>
        </div>
      )}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void submit(question);
        }}
        className="card mb-3 flex items-center gap-2 p-2 pl-4 focus-within:border-accent"
      >
        <input
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder={t.placeholder}
          className="flex-1 bg-transparent py-1.5 text-[15px] outline-none placeholder:text-muted"
          maxLength={500}
        />
        <button
          type="submit"
          disabled={busy || question.trim().length < 2}
          className="rounded-lg bg-accent p-2 text-white disabled:opacity-40"
          aria-label={t.send}
        >
          {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <ArrowUp className="h-4 w-4" />}
        </button>
      </form>
      <div className="mb-6 flex flex-wrap gap-2">
        {t.examples.map((q) => (
          <button
            key={q}
            disabled={busy}
            onClick={() => void submit(q)}
            className="rounded-full border border-line px-3 py-1 text-[13px] text-ink-2 hover:border-accent hover:text-accent disabled:opacity-40"
          >
            {q}
          </button>
        ))}
      </div>
      <div className="flex flex-col-reverse gap-4">
        {turns.map((t, i) => (
          <AnswerCard key={i} turn={t} />
        ))}
      </div>
    </>
  );
}
