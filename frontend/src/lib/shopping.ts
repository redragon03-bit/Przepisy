// Komunikat po dodaniu składników do listy zakupów

export function shoppingMessage(result: { added: number; skipped: string[]; already?: number }): string {
  const skipped = result.skipped.length ? ` Pominięto, bo masz w domu: ${result.skipped.join(", ")}.` : "";
  const already = result.already ? ` Dania już dodane wcześniej (${result.already}) pominięto.` : "";
  return `Dodano do listy zakupów (${result.added}).${skipped}${already}`;
}

// Kilka pozycji wpisanych naraz: "mleko, chleb, masło" albo w osobnych liniach (wklejone).
// Przecinek dziesiętny ("mleko 3,2%") nie dzieli.
export function splitItems(text: string): string[] {
  return text
    .split(/\s*(?:\n|;|,(?!\d))\s*/)
    .map((part) => part.trim())
    .filter(Boolean);
}

// 1 pozycja, 2-4 pozycje (22-24...), 5+ pozycji
export function itemsWord(n: number): string {
  if (n === 1) return "pozycja";
  const ones = n % 10;
  const tens = n % 100;
  return ones >= 2 && ones <= 4 && (tens < 12 || tens > 14) ? "pozycje" : "pozycji";
}
