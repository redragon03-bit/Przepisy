// Ekran aplikacji, z którego idzie zapytanie (nagłówek X-Ekran) - do statystyk korzystania
// w Ustawienia → Konto i domownicy. Nazwy zna serwer (backend/app/services/usage.py, SCREENS).
export function screenKey(pathname: string): string {
  const parts = pathname.split("/").filter(Boolean);
  if (!parts.length) return "przepisy";
  if (parts[0] === "przepis") return parts[2] === "edytuj" ? "edycja" : parts[2] === "gotuj" ? "gotowanie" : "przepis";
  if (parts[0] === "nowy") return "edycja";
  return parts[0];
}
