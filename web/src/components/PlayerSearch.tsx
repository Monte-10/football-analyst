import { Search } from "lucide-react";
import { useEffect, useState } from "react";
import { usePlayers, type PlayerRow } from "../api";
import { useNames, useT } from "../i18n";

export function useDebounced<T>(value: T, ms = 200): T {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return v;
}

export function SearchInput({ value, onChange, placeholder }: { value: string; onChange: (v: string) => void; placeholder: string }) {
  return (
    <label className="flex items-center gap-2 rounded-lg border border-line bg-surface px-3 py-2 focus-within:border-accent">
      <Search className="h-4 w-4 text-muted" />
      <input
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        className="w-full bg-transparent text-[14px] outline-none placeholder:text-muted"
      />
    </label>
  );
}

/** Type a name, pick a player. */
export function PlayerPicker({ onPick, exclude = [] }: { onPick: (p: PlayerRow) => void; exclude?: number[] }) {
  const [q, setQ] = useState("");
  const debounced = useDebounced(q);
  const { data } = usePlayers(debounced, "", 8);
  const t = useT();
  const n = useNames();
  const options = (data ?? []).filter((p) => !exclude.includes(p.player_id));
  return (
    <div className="relative w-full max-w-sm">
      <SearchInput value={q} onChange={setQ} placeholder={t.players.add} />
      {q.length >= 2 && options.length > 0 && (
        <ul className="card absolute z-20 mt-1 w-full overflow-hidden py-1 shadow-lg">
          {options.map((p) => (
            <li key={`${p.player_id}-${p.team}`}>
              <button
                className="flex w-full items-baseline gap-2 px-3 py-1.5 text-left text-[14px] hover:bg-surface-2"
                onClick={() => {
                  onPick(p);
                  setQ("");
                }}
              >
                <span className="font-medium">{p.player_name}</span>
                <span className="text-[12px] text-muted">{n.team(p.team)}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
