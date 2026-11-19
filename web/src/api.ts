import { useQuery } from "@tanstack/react-query";

export interface TableRow {
  position: number;
  team: string;
  matches: number;
  points: number;
  wins: number;
  draws: number;
  losses: number;
  goals_for: number;
  goals_against: number;
  goal_difference: number;
  xg_for: number;
  xg_against: number;
  last5: string;
}

export interface Leader {
  player_id: number;
  player_name: string;
  team: string;
  value: number;
}

export interface Overview {
  season: string;
  totals: { matches: number; goals: number; events: number };
  table: TableRow[];
  leaders: Record<"goals" | "assists" | "xg" | "npxg_plus_xa_per90", Leader[]>;
}

export interface TeamMatch {
  matchweek: number;
  match_date: string;
  opponent: string;
  home: boolean;
  goals_for: number;
  goals_against: number;
  xg_for: number;
  xg_against: number;
  result: "W" | "D" | "L";
}

export interface SquadPlayer {
  player_id: number;
  player_name: string;
  position: string;
  matches_played: number;
  minutes: number;
  goals: number;
  assists: number;
  xg: number;
  xa: number;
  npxg_plus_xa_per90: number;
}

export interface NetworkNode {
  player_id: number;
  name: string;
  minutes: number;
  x: number;
  y: number;
  passes: number;
}

export interface Team {
  season: TableRow & {
    xg_for_per_match: number;
    xg_against_per_match: number;
  };
  matches: TeamMatch[];
  squad: SquadPlayer[];
  form: {
    player_id: number;
    player_name: string;
    last5_goals: number;
    last5_assists: number;
    last5_npxg_plus_xa_per90: number;
    form_vs_season: number;
  }[];
  centre_back_pairs: {
    player_a_name: string;
    player_b_name: string;
    matches_together: number;
    minutes_together: number;
    goals_against: number;
    xg_against_per90: number;
    xg_for_per90: number;
  }[];
  pass_network: { nodes: NetworkNode[]; links: { a: string; b: string; passes: number }[] };
}

export interface PlayerRow {
  player_id: number;
  player_name: string;
  team: string;
  position: string;
  minutes: number;
  goals: number;
  assists: number;
  xg: number;
}

export interface SeasonStats {
  player_id: number;
  player_name: string;
  team: string;
  position: string;
  matches_played: number;
  starts: number;
  minutes: number;
  goals: number;
  non_penalty_goals: number;
  assists: number;
  shots: number;
  xg: number;
  non_penalty_xg: number;
  xa: number;
  key_passes: number;
  passes: number;
  pass_completion_pct: number;
  goals_per90: number;
  xg_per90: number;
  non_penalty_xg_per90: number;
  xa_per90: number;
  npxg_plus_xa_per90: number;
  key_passes_per90: number;
  shots_per90: number;
  passes_per90: number;
}

export interface Shot {
  x: number;
  y: number;
  xg: number;
  outcome: string;
  is_goal: boolean;
  minute: number;
  body_part: string;
  shot_type: string;
}

export interface Player {
  player: SeasonStats & { full_name: string; country: string; position_group: string | null };
  stints: SeasonStats[];
  percentiles: {
    peers: number;
    min_minutes: number;
    metrics: { metric: string; label: string; value: number | null; percentile: number | null }[];
  };
  form: {
    match_date: string;
    matchweek: number;
    team: string;
    opponent: string;
    minutes: number;
    goals: number;
    assists: number;
    xg: number;
    xa: number;
    last5_npxg_plus_xa_per90: number;
    season_npxg_plus_xa_per90: number;
  }[];
  shots: Shot[];
  partners: {
    player_id: number;
    player_name: string;
    passes: number;
    passes_to: number;
    passes_from: number;
  }[];
}

export interface AgentRun {
  name: string;
  answers: number;
  passed: number;
  repeats: number;
  latency_p50_s: number | null;
  latency_p95_s: number | null;
  by_category: Record<string, { passed: number; total: number }>;
  by_question: Record<string, { passed: number; total: number }>;
  failures: { id: string; run: number; failures: string[]; answer: string }[];
}

export interface JudgeRun {
  name: string;
  cases: number;
  agreement: number;
  judged: number;
  bad_caught: number;
  bad_total: number;
  false_alarms: number;
  good_total: number;
  rows: { id: string; expected: string; judged: string | null; reason: string; why: string }[];
}

export interface TraceBrief {
  trace_id: string;
  ts: string;
  question: string;
  model: string;
  total_s: number;
  tokens: number;
  tools: string[];
  stopped_reason: string;
  warnings: string[];
}

export interface Quality {
  agent_runs: AgentRun[];
  judge_runs: JudgeRun[];
  traces: {
    total: number;
    latency_p50_s: number | null;
    latency_p95_s: number | null;
    cost_usd: number;
    stopped_reasons: Record<string, number>;
    recent: TraceBrief[];
  };
}

export interface StepEvent {
  kind: "llm" | "tool" | "grounding";
  latency_ms: number;
  detail: {
    tool_calls?: string[];
    input_tokens?: number;
    output_tokens?: number;
    name?: string;
    args?: Record<string, unknown>;
    error?: string | null;
    unsupported?: string[];
    // a failed model call carries only `error`
  };
}

export interface AnswerEvent {
  question: string;
  text: string;
  model: string;
  steps: StepEvent[];
  queries: { sql: string; params: unknown[]; columns: string[]; rows: unknown[][]; row_count: number; truncated: boolean }[];
  charts: string[];
  warnings: string[];
  unsupported_numbers: string[];
  input_tokens: number;
  output_tokens: number;
  cost_usd: number;
  total_ms: number;
  stopped_reason: string;
  trace_id: string;
}

export interface Health {
  profile: string;
  model: string;
  model_reachable: boolean;
  busy: boolean;
}

async function get<T>(path: string): Promise<T> {
  const res = await fetch(path);
  if (!res.ok) throw new Error(`${res.status}: ${(await res.text()) || res.statusText}`);
  return res.json();
}

export const useOverview = () => useQuery({ queryKey: ["overview"], queryFn: () => get<Overview>("/api/overview") });
export const useTeam = (name: string) =>
  useQuery({ queryKey: ["team", name], queryFn: () => get<Team>(`/api/teams/${encodeURIComponent(name)}`) });
export const usePlayers = (q: string, team = "", limit = 50) =>
  useQuery({
    queryKey: ["players", q, team, limit],
    queryFn: () => get<PlayerRow[]>(`/api/players?${new URLSearchParams({ q, team, limit: String(limit) })}`),
  });
export const usePlayer = (id: number) =>
  useQuery({ queryKey: ["player", id], queryFn: () => get<Player>(`/api/players/${id}`), enabled: id > 0 });
export const useCompare = (ids: number[]) =>
  useQuery({
    queryKey: ["compare", ids],
    queryFn: () => get<SeasonStats[]>(`/api/compare?ids=${ids.join(",")}`),
    enabled: ids.length >= 2,
  });
export const useQuality = () => useQuery({ queryKey: ["quality"], queryFn: () => get<Quality>("/api/quality") });
export const useHealth = () =>
  useQuery({ queryKey: ["health"], queryFn: () => get<Health>("/api/health"), refetchInterval: 15000 });
export const useTrace = (id: string | null) =>
  useQuery({ queryKey: ["trace", id], queryFn: () => get<AnswerEvent>(`/api/traces/${id}`), enabled: !!id });

export type AskEvent =
  | { type: "start"; data: { trace_id: string; model: string } }
  | { type: "step"; data: StepEvent }
  | { type: "answer"; data: AnswerEvent }
  | { type: "error"; data: { message: string } };

/** POST + server-sent events: EventSource only does GET. */
export async function ask(question: string, onEvent: (e: AskEvent) => void, signal?: AbortSignal) {
  const res = await fetch("/api/ask", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
    signal,
  });
  if (!res.ok || !res.body) {
    const detail = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(detail.detail ?? res.statusText);
  }
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += value;
    let cut;
    while ((cut = buffer.indexOf("\n\n")) >= 0) {
      const block = buffer.slice(0, cut);
      buffer = buffer.slice(cut + 2);
      const event = /^event: (.*)$/m.exec(block)?.[1];
      const data = /^data: (.*)$/m.exec(block)?.[1];
      if (event && data) onEvent({ type: event, data: JSON.parse(data) } as AskEvent);
    }
  }
}

export interface XiPlayer {
  player_id: number;
  player_name: string;
  team: string;
  position: string;
  minutes: number;
  value: number;
}

export interface BestXi {
  formation: string;
  criterion: string;
  min_minutes: number;
  slots: { role: string; x: number; y: number; metric: string; player: XiPlayer | null; alternatives: XiPlayer[] }[];
  notes: string[];
}

export interface FitCandidate {
  player_id: number;
  player_name: string;
  team: string;
  position: string;
  minutes: number;
  fit_per90: number;
  fit_share_pct: number;
}

export interface Fit {
  player: { player_id: number; player_name: string; team: string };
  zones: { zx: number; zy: number; share: number }[];
  candidates: FitCandidate[];
  current_teammates: FitCandidate[];
  notes: string[];
}

export const useBestXi = (criterion: string, formation: string, minMinutes: number) =>
  useQuery({
    queryKey: ["best-xi", criterion, formation, minMinutes],
    queryFn: () =>
      get<BestXi>(`/api/scenarios/best-xi?${new URLSearchParams({ criterion, formation, min_minutes: String(minMinutes) })}`),
  });
export const useFit = (playerId: number, group: string) =>
  useQuery({
    queryKey: ["fit", playerId, group],
    queryFn: () => get<Fit>(`/api/scenarios/fit?${new URLSearchParams({ player_id: String(playerId), group })}`),
  });
