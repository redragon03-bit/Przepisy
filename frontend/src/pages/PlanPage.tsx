import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api, isoDay, PlanEntry, RecipeSummary } from "../api";
import PlanSuggestSheet from "../components/PlanSuggestSheet";
import Sheet from "../components/Sheet";
import { addDays, dayLabel, mondayOf, nextDays } from "../lib/days";
import { afterChanges } from "../lib/offlineShopping";
import { loadWeeks, savedWeek } from "../lib/planCache";
import { loadPlanSuggestion, setPlanSuggestionOpen } from "../lib/planSuggestion";
import { shoppingMessage } from "../lib/shopping";
import { useToast } from "../lib/toast";

// Plan posiłków na tydzień: przepisy na każdy dzień + lista zakupów z całego tygodnia.
// "Zaplanuj z AI" układa obiady z zapisanych przepisów.
export default function PlanPage({ aiEnabled }: { aiEnabled: boolean }) {
  const [monday, setMonday] = useState(() => mondayOf(new Date()));
  // Oglądany tydzień: od razu zapamiętany w telefonie (null = telefon go nie zna), świeży z serwera w tle
  const [saved, setEntries] = useState<PlanEntry[] | null>(null);
  const entries = saved ?? [];
  const [offline, setOffline] = useState(false);
  const [addingTo, setAddingTo] = useState<string | null>(null);
  const [q, setQ] = useState("");
  const [results, setResults] = useState<RecipeSummary[]>([]);
  const [searched, setSearched] = useState(false);
  // Minione dni bieżącego tygodnia są zwinięte w jeden wiersz - tydzień zaczyna się od dziś
  const [showPast, setShowPast] = useState(false);
  const [message, setMessage] = useState("");
  // Po powrocie z przepisu otwartego z propozycji AI panel otwiera się znowu z tą samą propozycją
  const [suggesting, setSuggesting] = useState(() => !!loadPlanSuggestion()?.open);
  // Pozycja planu, dla której wybieramy liczbę porcji
  const [servingsFor, setServingsFor] = useState<PlanEntry | null>(null);
  const { run } = useToast();

  const days = Array.from({ length: 7 }, (_, i) => addDays(monday, i));
  const start = isoDay(days[0]);
  const end = isoDay(days[6]);

  // Numer ostatniego pytania o plan. Spóźniona odpowiedź (np. o tydzień, z którego już wyszliśmy)
  // nie może podmienić nowszej
  const asked = useRef(0);
  const refresh = async () => {
    const id = ++asked.current;
    const fresh = await loadWeeks(monday).catch(() => null);
    if (id !== asked.current) return;
    setOffline(!fresh);
    if (fresh) setEntries(fresh);
  };
  useEffect(() => {
    setEntries(savedWeek(start));
    refresh();
    window.addEventListener("online", refresh);
    return () => window.removeEventListener("online", refresh);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [start]);

  // Wyszukiwarka przepisów przy dodawaniu do dnia
  useEffect(() => {
    if (addingTo === null) return;
    // Po zmianie słowa spóźniona odpowiedź na poprzednie już się nie liczy
    let current = true;
    const timer = setTimeout(
      () =>
        api.listRecipes(q, []).then(
          (r) => {
            if (!current) return;
            setResults(r.slice(0, 20));
            setSearched(true);
          },
          () => undefined,
        ),
      250,
    );
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [q, addingTo]);

  const startAdding = (day: string) => {
    setQ("");
    setSearched(false);
    setAddingTo(day);
  };

  const add = async (recipe: RecipeSummary) => {
    const day = addingTo!;
    setAddingTo(null);
    if (!(await run(() => api.addToPlan(day, recipe.id)))) return;
    refresh();
  };

  const toShopping = async () => {
    const result = await run(() => afterChanges(() => api.addPlanToShopping(start, end)));
    if (!result) return;
    setMessage(result.added || result.skipped.length ? shoppingMessage(result) : "W tym tygodniu nic nie jest zaplanowane.");
  };

  const today = isoDay(new Date());
  const thisWeek = days.some((d) => isoDay(d) === today);
  const past = thisWeek ? days.filter((d) => isoDay(d) < today) : [];
  const shown = showPast ? days : days.filter((d) => !past.includes(d));
  const range = `${days[0].toLocaleDateString("pl-PL", { day: "numeric", month: "short" })} – ${days[6].toLocaleDateString("pl-PL", { day: "numeric", month: "short" })}`;

  return (
    <>
      <header className="topbar">
        <button type="button" className="link week-arrow" onClick={() => setMonday(addDays(monday, -7))} aria-label="Poprzedni tydzień">
          ‹
        </button>
        <h1>{range}</h1>
        <button type="button" className="link week-arrow" onClick={() => setMonday(addDays(monday, 7))} aria-label="Następny tydzień">
          ›
        </button>
      </header>
      {offline && (
        <p className="box warning small">
          {saved ? "Brak połączenia - to plan zapamiętany w telefonie." : "Brak połączenia - tego tygodnia nie ma w pamięci telefonu."}
        </p>
      )}

      {thisWeek && past.length > 0 && (
        <button type="button" className="box plan-past" aria-expanded={showPast} onClick={() => setShowPast(!showPast)}>
          <span className="grow">Wcześniej w tym tygodniu ({past.length})</span>
          <span aria-hidden="true">{showPast ? "▾" : "▸"}</span>
        </button>
      )}
      {shown.map((day) => {
        const key = isoDay(day);
        const planned = entries.filter((e) => e.day === key);
        return (
          // Stuknięcie w pustą część karty (albo w „+”) otwiera panel z wyszukiwarką przepisów
          <section
            key={key}
            className={`box plan-day ${key === today ? "today" : ""} ${key < today ? "past" : ""}`}
            onClick={(e) => {
              if (!(e.target as HTMLElement).closest("a, button")) startAdding(key);
            }}
          >
            <div className="row">
              <h2>{day.toLocaleDateString("pl-PL", { weekday: "long", day: "numeric" })}</h2>
              <button type="button" className="icon plan-add" aria-label={`Dodaj przepis: ${dayLabel(key)}`} onClick={() => startAdding(key)}>
                +
              </button>
            </div>
            {planned.map((entry) => (
              <div key={entry.id} className="row plan-entry">
                <Link to={`/przepis/${entry.recipe.id}`} className="grow">
                  {entry.recipe.title}
                </Link>
                {entry.base_servings && (
                  <button type="button" className="link muted small" onClick={() => setServingsFor(entry)} aria-label="Liczba porcji">
                    {entry.servings ?? entry.base_servings} por.
                  </button>
                )}
                <button
                  type="button"
                  className="icon"
                  aria-label="Usuń z planu"
                  onClick={async () => {
                    await run(() => api.removeFromPlan(entry.id));
                    refresh();
                  }}
                >
                  ✕
                </button>
              </div>
            ))}
          </section>
        );
      })}
      {addingTo && (
        <Sheet title={`Dodaj na: ${dayLabel(addingTo)}`} onClose={() => setAddingTo(null)} list>
          <div className="plan-search">
            <input
              type="search"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Szukaj przepisu…"
              aria-label="Szukaj przepisu"
              enterKeyHint="search"
              autoFocus
            />
          </div>
          {results.map((r) => (
            <button key={r.id} type="button" className="sheet-row" onClick={() => add(r)}>
              {r.favorite ? "❤️ " : ""}
              {r.title}
            </button>
          ))}
          {searched && !results.length && <p className="muted small center">Nic nie znaleziono.</p>}
        </Sheet>
      )}

      {aiEnabled && (
        <button type="button" className="wide" onClick={() => setSuggesting(true)}>
          ✨ Zaplanuj z AI
        </button>
      )}
      <button type="button" className="primary wide" onClick={toShopping}>
        🛒 Składniki z tygodnia do listy zakupów
      </button>
      {message && <p className="muted small center">{message}</p>}
      {servingsFor && (
        <Sheet title="Na ile porcji?" onClose={() => setServingsFor(null)} list>
          {Array.from({ length: 12 }, (_, i) => i + 1).map((n) => (
            <button
              key={n}
              type="button"
              className="sheet-row"
              onClick={async () => {
                setServingsFor(null);
                if (await run(() => api.setPlanServings(servingsFor.id, n))) refresh();
              }}
            >
              {n} {n === (servingsFor.servings ?? servingsFor.base_servings) ? "✓" : ""}
              {n === servingsFor.base_servings ? <span className="muted small"> (jak w przepisie)</span> : null}
            </button>
          ))}
        </Sheet>
      )}
      {suggesting && (
        <PlanSuggestSheet
          // Dni oglądanego tygodnia od dziś (tydzień miniony: najbliższe 7 dni); na start zaznaczone te bez planu
          days={(days.some((d) => isoDay(d) >= today) ? days.map(isoDay).filter((day) => day >= today) : nextDays().map((d) => d.day)).map(
            (day) => ({ day, free: !entries.some((e) => e.day === day) }),
          )}
          onClose={() => {
            setPlanSuggestionOpen(false);
            setSuggesting(false);
          }}
          onSaved={() => {
            setSuggesting(false);
            refresh();
          }}
        />
      )}
    </>
  );
}
