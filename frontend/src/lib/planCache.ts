import { api, isoDay, PlanEntry } from "../api";
import { readCached, writeCached } from "./cachedLoad";
import { addDays } from "./days";

// Plan posiłków zapamiętany w telefonie tydzień po tygodniu - widać go też bez internetu.
// Wystarczy kilka ostatnio pobranych tygodni, starsze wypadają.
const KEY = "plan-weeks";
const LIMIT = 8;

type Week = { monday: string; entries: PlanEntry[] };

const weeks = () => readCached<Week[]>(KEY) ?? [];

// Zapamiętany tydzień od poniedziałku `monday` ("2026-12-21"); null = telefon go nie zna
export function savedWeek(monday: string): PlanEntry[] | null {
  return weeks().find((week) => week.monday === monday)?.entries ?? null;
}

// Pobiera `count` kolejnych tygodni jednym zapytaniem i zapamiętuje każdy osobno
export async function loadWeeks(monday: Date, count = 1): Promise<PlanEntry[]> {
  const entries = await api.listPlan(isoDay(monday), isoDay(addDays(monday, 7 * count - 1)));
  const fresh = Array.from({ length: count }, (_, i): Week => {
    const [first, last] = [isoDay(addDays(monday, 7 * i)), isoDay(addDays(monday, 7 * i + 6))];
    return { monday: first, entries: entries.filter((e) => e.day >= first && e.day <= last) };
  });
  const others = weeks().filter((week) => !fresh.some((f) => f.monday === week.monday));
  writeCached(KEY, [...others, ...fresh].slice(-LIMIT));
  return entries;
}
