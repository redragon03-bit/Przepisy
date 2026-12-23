import { isoDay } from "../api";

// Poniedziałek tygodnia, w którym jest `date`
export function mondayOf(date: Date): Date {
  return addDays(date, -((date.getDay() + 6) % 7));
}

export function addDays(date: Date, days: number): Date {
  const result = new Date(date);
  result.setDate(date.getDate() + days);
  return result;
}

// Najbliższe dni do zaplanowania posiłku: "Dziś", "Jutro", "sobota 25 paź"
export function nextDays(count = 7): { day: string; label: string }[] {
  return Array.from({ length: count }, (_, i) => {
    const date = new Date();
    date.setDate(date.getDate() + i);
    const label = i === 0 ? "Dziś" : i === 1 ? "Jutro" : date.toLocaleDateString("pl-PL", { weekday: "long", day: "numeric", month: "short" });
    return { day: isoDay(date), label };
  });
}

export function dayLabel(day: string): string {
  return new Date(`${day}T12:00`).toLocaleDateString("pl-PL", { weekday: "long", day: "numeric", month: "long" });
}

// Krótko, do przycisków: "pon. 27"
export function shortDayLabel(day: string): string {
  return new Date(`${day}T12:00`).toLocaleDateString("pl-PL", { weekday: "short", day: "numeric" }).replace(",", "");
}
