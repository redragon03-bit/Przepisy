import { useEffect, useState } from "react";
import { AccountStats, api, UsageStats } from "../api";
import Sheet from "./Sheet";

// Okresy w przełączniku; 0 = całość
const PERIODS = [
  { days: 7, label: "7 dni" },
  { days: 30, label: "30 dni" },
  { days: 0, label: "Całość" },
];

const number = new Intl.NumberFormat("pl-PL");

function duration(minutes: number): string {
  if (minutes < 60) return `${minutes} min`;
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  return rest ? `${hours} h ${rest} min` : `${hours} h`;
}

function tokens(count: number): string {
  if (count < 1000) return number.format(count);
  if (count < 1_000_000) return `${number.format(Math.round(count / 100) / 10)} tys.`;
  return `${number.format(Math.round(count / 100_000) / 10)} mln`;
}

function days(count: number): string {
  return count === 1 ? "1 dzień" : `${count} dni`;
}

function lastSeen(value: string | null): string {
  if (!value) return "";
  const date = new Date(value);
  const today = new Date();
  const time = date.toLocaleTimeString("pl-PL", { hour: "2-digit", minute: "2-digit" });
  if (date.toDateString() === today.toDateString()) return `dziś ${time}`;
  const yesterday = new Date(today);
  yesterday.setDate(today.getDate() - 1);
  if (date.toDateString() === yesterday.toDateString()) return `wczoraj ${time}`;
  return date.toLocaleDateString("pl-PL", { day: "numeric", month: "short" });
}

function list(items: { label: string; count: number }[], limit = 5): string {
  return items
    .slice(0, limit)
    .map((i) => `${i.label} ${i.count}`)
    .join(" · ");
}

/** Ustawienia → Konto i domownicy → Statystyki: kto ile i jak korzysta z aplikacji. */
export default function StatsSheet({ onClose }: { onClose: () => void }) {
  const [period, setPeriod] = useState(30);
  const [stats, setStats] = useState<UsageStats | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let current = true;
    setError("");
    api.usageStats(period).then(
      (data) => current && setStats(data),
      (e: Error) => current && setError(e.message),
    );
    return () => {
      current = false;
    };
  }, [period]);

  const since = stats?.tracking_since ? new Date(stats.tracking_since).toLocaleDateString("pl-PL", { dateStyle: "medium" }) : null;

  return (
    <Sheet title="📊 Statystyki korzystania" onClose={onClose} list className="stats-sheet">
      <div className="segmented" role="group" aria-label="Okres">
        {PERIODS.map((p) => (
          <button
            key={p.days}
            type="button"
            aria-pressed={period === p.days}
            onClick={() => {
              if (p.days === period) return;
              // Stare liczby znikają, żeby nie wyglądały na dane z nowego okresu
              setStats(null);
              setPeriod(p.days);
            }}
          >
            {p.label}
          </button>
        ))}
      </div>
      {error && <p className="box warning small">{error}</p>}
      {!stats && !error && <p className="muted small">Ładowanie…</p>}
      {stats?.accounts.map((a) => <PersonCard key={a.account} stats={a} />)}
      {stats && (
        <p className="muted small">
          Przepisy, gotowanie i plan obejmują też czas sprzed statystyk. Czas, ekrany, AI i zakupy{" "}
          {since ? `liczę od ${since}` : "zaczynam liczyć od tej wersji"}. Czas jest przybliżony: przerwa dłuższa niż 5 minut się nie liczy.
        </p>
      )}
    </Sheet>
  );
}

function PersonCard({ stats: s }: { stats: AccountStats }) {
  const background = s.account < 0;
  return (
    <section className="stats-card" aria-label={`Statystyki: ${s.name}`}>
      <div className="stats-head">
        <b>{s.name}</b>
        {s.last_seen && <span className="muted small">ostatnio {lastSeen(s.last_seen)}</span>}
      </div>
      {!background && (
        <div className="stats-tiles">
          <Tile value={duration(s.minutes)} label={s.active_days ? `w ${days(s.active_days)}` : "w aplikacji"} />
          <Tile value={number.format(s.recipes_added)} label="dodane przepisy" />
          <Tile value={number.format(s.cooked)} label="ugotowane" />
          <Tile value={number.format(s.ai_calls)} label="zapytania AI" />
        </div>
      )}
      <ul className="stats-lines small">
        {s.recipes_by_source.length > 0 && <li>Dodane: {s.recipes_by_source.map((r) => `${r.count} ${r.label}`).join(" · ")}</li>}
        {s.top_cooked.length > 0 && <li>Najczęściej gotowane: {s.top_cooked.map((r) => `${r.title} (${r.count})`).join(", ")}</li>}
        {s.screens.length > 0 && <li>Najczęściej używa: {list(s.screens)}</li>}
        {(s.shopping_added > 0 || s.plan_days > 0) && (
          <li>
            Zakupy: {number.format(s.shopping_added)} poz. · plan posiłków: {days(s.plan_days)}
          </li>
        )}
        {s.ai_features.length > 0 && <li>AI do: {list(s.ai_features, 6)}</li>}
        {s.ai_providers.map((p) => (
          <li key={p.provider}>
            {p.provider}: {number.format(p.calls)} odp.
            {p.failures > 0 && ` · ${p.failures} błędów`}
            {p.rate_limited > 0 && <span className="stats-limit"> · {p.rate_limited}× limit</span>}
            {p.tokens_in + p.tokens_out > 0 && ` · ${tokens(p.tokens_in + p.tokens_out)} tokenów`}
          </li>
        ))}
        {background && s.ai_calls === 0 && <li className="muted">Bez udanych zapytań AI w tym okresie.</li>}
        {!background && s.minutes === 0 && s.recipes_added === 0 && s.cooked === 0 && s.ai_calls === 0 && s.shopping_added === 0 && s.plan_days === 0 && (
          <li className="muted">Nic w tym okresie.</li>
        )}
      </ul>
    </section>
  );
}

function Tile({ value, label }: { value: string; label: string }) {
  return (
    <div className="stats-tile">
      <b>{value}</b>
      <span className="muted small">{label}</span>
    </div>
  );
}
