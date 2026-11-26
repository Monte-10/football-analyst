import { AlertTriangle } from "lucide-react";
import { useEffect, useRef, type ReactNode } from "react";
import { useLang, useT } from "../i18n";

export function Card({
  id,
  title,
  subtitle,
  action,
  children,
  className = "",
}: {
  id?: string;
  title?: ReactNode;
  subtitle?: ReactNode;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  const ref = useRef<HTMLElement>(null);
  useEffect(() => {
    // Cards mount after their data loads, so a #section link can only scroll now.
    if (id && location.hash === `#${id}`) ref.current?.scrollIntoView({ block: "start" });
  }, [id]);
  return (
    <section id={id} ref={ref} className={`card scroll-mt-20 p-5 ${className}`}>
      {(title || action) && (
        <header className="mb-4 flex items-start justify-between gap-4">
          <div>
            {title && <h2 className="text-[15px] font-semibold">{title}</h2>}
            {subtitle && <p className="mt-0.5 text-[13px] text-ink-2">{subtitle}</p>}
          </div>
          {action}
        </header>
      )}
      {children}
    </section>
  );
}

export function StatTile({ label, value, hint }: { label: string; value: ReactNode; hint?: ReactNode }) {
  return (
    <div className="card px-4 py-3">
      <div className="text-[12px] text-ink-2">{label}</div>
      <div className="mt-1 text-[26px] font-semibold leading-tight">{value}</div>
      {hint && <div className="mt-0.5 text-[12px] text-muted">{hint}</div>}
    </div>
  );
}

const RESULT_STYLE: Record<string, string> = {
  W: "bg-[var(--good)] text-white",
  D: "bg-[var(--surface-2)] text-ink-2 border border-line",
  L: "bg-[var(--critical)] text-white",
};
export function FormPills({ results }: { results: string }) {
  const t = useT().results;
  const label = { W: t.W, D: t.D, L: t.L } as Record<string, string>;
  const letter = { W: t.W1, D: t.D1, L: t.L1 } as Record<string, string>;
  return (
    <span className="inline-flex gap-1" aria-label={`${t.last}: ${results.split("").map((r) => label[r]).join(", ")}`}>
      {results.split("").map((r, i) => (
        <span
          key={i}
          title={label[r]}
          className={`inline-flex h-5 w-5 items-center justify-center rounded text-[11px] font-semibold ${RESULT_STYLE[r]}`}
        >
          {letter[r]}
        </span>
      ))}
    </span>
  );
}

export function Badge({ children, tone = "neutral" }: { children: ReactNode; tone?: "neutral" | "accent" | "warning" | "good" | "critical" }) {
  const tones = {
    neutral: "bg-surface-2 text-ink-2",
    accent: "bg-accent-soft text-accent",
    warning: "bg-[color-mix(in_oklab,var(--warning)_22%,transparent)] text-ink",
    good: "bg-[color-mix(in_oklab,var(--good)_18%,transparent)] text-good",
    critical: "bg-[color-mix(in_oklab,var(--critical)_18%,transparent)] text-critical",
  };
  return <span className={`inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-[12px] font-medium ${tones[tone]}`}>{children}</span>;
}

export function Loading() {
  const label = useT().common.loading;
  const block = "animate-pulse rounded-xl bg-surface-2";
  return (
    <div aria-busy="true" aria-label={label}>
      <div className={`${block} mb-2 h-4 w-40`} />
      <div className={`${block} mb-6 h-8 w-72`} />
      <div className="mb-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className={`${block} h-20`} />
        ))}
      </div>
      <div className="grid gap-6 xl:grid-cols-2">
        <div className={`${block} h-72`} />
        <div className={`${block} h-72`} />
      </div>
    </div>
  );
}

export function ErrorBox({ error }: { error: unknown }) {
  const t = useT();
  return (
    <div className="card flex items-start gap-2 p-4 text-[14px]">
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-critical" />
      <div>
        <div className="font-medium">{t.common.loadError}</div>
        <div className="text-ink-2">{error instanceof Error ? error.message : String(error)}</div>
      </div>
    </div>
  );
}

export function PageHeader({ eyebrow, title, children }: { eyebrow?: ReactNode; title: ReactNode; children?: ReactNode }) {
  const app = useT().appName;
  useEffect(() => {
    document.title = typeof title === "string" ? `${title} · ${app}` : app;
  }, [title, app]);
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        {eyebrow && <div className="mb-1 text-[13px] text-ink-2">{eyebrow}</div>}
        <h1 className="text-[26px] font-semibold tracking-tight">{title}</h1>
      </div>
      {children}
    </div>
  );
}

export const fmt = {
  int: (v: number | null | undefined) => (v == null ? "–" : Math.round(v).toLocaleString("en-US")),
  dec: (v: number | null | undefined, d = 2) => (v == null ? "–" : v.toFixed(d)),
  pct: (v: number | null | undefined) => (v == null ? "–" : `${v.toFixed(1)}%`),
  signed: (v: number, d = 1) => `${v > 0 ? "+" : ""}${v.toFixed(d)}`,
  date: (s: string, lang = "en") => new Date(s).toLocaleDateString(lang === "es" ? "es-ES" : "en-GB", { day: "numeric", month: "short" }),
};

export const useDateFmt = () => {
  const { lang } = useLang();
  return (s: string) => fmt.date(s, lang);
};

export function Th({ children, right = false }: { children?: ReactNode; right?: boolean }) {
  return (
    <th className={`border-b border-line px-2 py-2 text-[12px] font-medium text-muted ${right ? "text-right" : "text-left"}`}>
      {children}
    </th>
  );
}

export function Td({ children, right = false, className = "" }: { children?: ReactNode; right?: boolean; className?: string }) {
  return <td className={`border-b border-line px-2 py-2 ${right ? "text-right tabular" : ""} ${className}`}>{children}</td>;
}
