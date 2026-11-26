import { Activity, BarChart3, FlaskConical, GitCompareArrows, Languages, LayoutDashboard, MessageSquareText, Moon, Shield, Sun, Users } from "lucide-react";
import { useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { useHealth } from "../api";
import { useLang } from "../i18n";
import { currentTheme, setTheme } from "../theme";
import { ErrorBoundary } from "./ErrorBoundary";

const NAV = [
  { to: "/", key: "overview", icon: LayoutDashboard, end: true },
  { to: "/teams", key: "teams", icon: Shield },
  { to: "/players", key: "players", icon: Users },
  { to: "/compare", key: "compare", icon: GitCompareArrows },
  { to: "/scenarios", key: "scenarios", icon: FlaskConical },
  { to: "/ask", key: "ask", icon: MessageSquareText },
  { to: "/quality", key: "quality", icon: Activity },
] as const;

function ModelStatus() {
  const { t } = useLang();
  const { data } = useHealth();
  if (!data) return null;
  const on = data.model_reachable;
  return (
    <div className="flex items-center gap-2 text-[12px] text-ink-2" title={on ? `${t.model.ready}: ${data.model}` : t.model.offlineHint}>
      <span className={`h-2 w-2 rounded-full ${on ? "bg-[var(--good)]" : "bg-[var(--muted)]"}`} />
      <span className="hidden sm:inline">{on ? data.model : t.model.offline}</span>
    </div>
  );
}

function ThemeToggle() {
  const { t } = useLang();
  const [theme, set] = useState(currentTheme());
  const next = theme === "dark" ? "light" : "dark";
  return (
    <button
      onClick={() => {
        setTheme(next);
        set(next);
      }}
      className="rounded-md p-1.5 text-ink-2 hover:bg-surface-2"
      aria-label={next === "light" ? t.theme.toLight : t.theme.toDark}
    >
      {theme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
    </button>
  );
}

function LangToggle() {
  const { lang, t, setLang } = useLang();
  return (
    <button
      onClick={() => setLang(lang === "en" ? "es" : "en")}
      className="flex items-center gap-1.5 rounded-md px-2 py-1 text-[12px] text-ink-2 hover:bg-surface-2"
      aria-label={t.lang.label}
    >
      <Languages className="h-4 w-4" /> <span className="hidden sm:inline">{t.lang.switchTo}</span>
    </button>
  );
}

export function Layout() {
  const { t } = useLang();
  const location = useLocation();
  return (
    <div className="flex min-h-screen">
      <aside className="sticky top-0 hidden h-screen w-60 shrink-0 flex-col border-r border-line bg-surface px-3 py-5 md:flex">
        <div className="mb-6 flex items-center gap-2 px-2">
          <BarChart3 className="h-5 w-5 text-accent" />
          <div>
            <div className="text-[15px] font-semibold leading-tight">{t.appName}</div>
            <div className="text-[12px] text-muted">{t.season}</div>
          </div>
        </div>
        <nav className="flex flex-col gap-0.5">
          {NAV.map(({ to, key, icon: Icon, ...rest }) => (
            <NavLink
              key={to}
              to={to}
              end={"end" in rest}
              className={({ isActive }) =>
                `flex items-center gap-2.5 rounded-md px-2 py-1.5 text-[14px] ${
                  isActive ? "bg-accent-soft font-medium text-accent" : "text-ink-2 hover:bg-surface-2 hover:text-ink"
                }`
              }
            >
              <Icon className="h-4 w-4" />
              {t.nav[key]}
            </NavLink>
          ))}
        </nav>
        <div className="mt-auto px-2 text-[11px] leading-relaxed text-muted">{t.footer}</div>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-10 flex items-center justify-between gap-4 border-b border-line bg-[color-mix(in_oklab,var(--page)_85%,transparent)] px-4 py-2.5 backdrop-blur md:px-8">
          <nav className="flex min-w-0 gap-3 overflow-x-auto text-[13px] md:hidden">
            {NAV.map(({ to, key, ...rest }) => (
              <NavLink key={to} to={to} end={"end" in rest} className={({ isActive }) => `whitespace-nowrap ${isActive ? "font-medium text-accent" : "text-ink-2"}`}>
                {t.nav[key]}
              </NavLink>
            ))}
          </nav>
          <div className="hidden md:block" />
          <div className="flex shrink-0 items-center gap-2">
            <ModelStatus />
            <LangToggle />
            <ThemeToggle />
          </div>
        </header>
        <main className="mx-auto w-full max-w-[1280px] flex-1 px-4 py-6 md:px-8 md:py-8">
          <ErrorBoundary key={location.pathname}>
            <Outlet />
          </ErrorBoundary>
        </main>
      </div>
    </div>
  );
}
