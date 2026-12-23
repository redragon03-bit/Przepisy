// Komunikat po dodaniu składników do listy zakupów

export function shoppingMessage(result: { added: number; skipped: string[]; already?: number }): string {
  const skipped = result.skipped.length ? ` Pominięto, bo masz w domu: ${result.skipped.join(", ")}.` : "";
  const already = result.already ? ` Dania już dodane wcześniej (${result.already}) pominięto.` : "";
  return `Dodano do listy zakupów (${result.added}).${skipped}${already}`;
}

// Kilka pozycji wpisanych naraz: "mleko, chleb, masło" albo w osobnych liniach (wklejone).
// Przecinek dziesiętny ("mleko 3,2%") nie dzieli.
// Ilość po przecinku zostaje przy produkcie ("pomidory, 1 kg"), a punktory z wklejonej listy
// ("- mleko", "1. chleb") znikają.
export function splitItems(text: string): string[] {
  const items: string[] = [];
  for (const line of text.split(/\s*[\n;]\s*/)) {
    const clean = line.replace(/^\s*(?:[-•*–]|\d+[.)])\s+/, "");
    clean.split(/\s*,(?!\d)\s*/).forEach((part, i) => {
      const value = part.trim();
      if (!value) return;
      if (i > 0 && /^\d/.test(value) && items.length) items[items.length - 1] += `, ${value}`;
      else items.push(value);
    });
  }
  return items;
}

// 1 pozycja, 2-4 pozycje (22-24...), 5+ pozycji
export function itemsWord(n: number): string {
  if (n === 1) return "pozycja";
  const ones = n % 10;
  const tens = n % 100;
  return ones >= 2 && ones <= 4 && (tens < 12 || tens > 14) ? "pozycje" : "pozycji";
}
