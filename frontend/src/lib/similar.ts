// Czy dwie pozycje to ten sam produkt: "Kurczak piersi" i "Pierś z kurczaka", "pomidory" i "2 kg pomidorów".
// Odmiana, szyk wyrazów, ilość i krótkie wyrazy ("z", "do") się nie liczą. To samo robi serwer
// (similar() w services/ingredients.py), żeby spiżarnia i lista zakupów zgadzały się ze sobą.

// Jak fold() w stepIngredients.ts (tu bez importu, żeby test w Node działał bez budowania)
function fold(text: string): string {
  return text.toLowerCase().replace(/ł/g, "l").normalize("NFKD").replace(/\p{M}/gu, "");
}

const FILLER = new Set(["z", "ze", "do", "w", "we", "na", "i", "o", "od", "dla", "bez"]);
const UNITS = new Set(["g", "kg", "dag", "ml", "l", "szt", "sztuk", "sztuki", "sztuka", "op", "opak", "opakowanie", "opakowania", "x"]);

export function productWords(text: string): string[] {
  return fold(text)
    .replace(/\(.*?\)/g, " ")
    .split(/[^a-z0-9]+/)
    .filter((w) => w && !FILLER.has(w) && !UNITS.has(w) && !/^\d/.test(w) && !/^x\d+$/.test(w));
}

// Inne produkty, które różnią się od podstawowego tylko końcówką: "cukierki" to nie "cukier", "oliwki"
// to nie "oliwa". Ta sama lista jest na serwerze (services/ingredients.py: _OTHER_PRODUCTS).
const OTHER_PRODUCTS = [
  ["cukierk", "cukierek"], ["oliwk", "oliwek"], ["olejek", "olejk"], ["kaszank", "kaszanek"],
  ["kaszk", "kaszek"], ["fasolk", "fasolek"], ["smietank", "smietanek"], ["salatk", "salatek"],
  ["ciastk", "ciastek"], ["czekoladk", "czekoladek"], ["herbatnik"], ["makaronik"],
  ["pasztecik"],
];

function otherProduct(word: string): number {
  return OTHER_PRODUCTS.findIndex((starts) => starts.some((start) => word.startsWith(start)));
}

// Ten sam wyraz w innej formie: "pomidor" i "pomidory", "piersi" i "pierś"
function sameWord(a: string, b: string): boolean {
  if (a === b) return true;
  if (otherProduct(a) !== otherProduct(b)) return false;
  let common = 0;
  while (common < Math.min(a.length, b.length) && a[common] === b[common]) common++;
  return common >= 4 && common >= Math.min(a.length, b.length) - 1 && Math.max(a.length, b.length) - common <= 3;
}

export function sameProduct(a: string, b: string): boolean {
  const wordsA = productWords(a);
  const left = productWords(b);
  if (!wordsA.length || wordsA.length !== left.length) return false;
  for (const word of wordsA) {
    const at = left.findIndex((other) => sameWord(word, other));
    if (at < 0) return false;
    left.splice(at, 1);
  }
  return true;
}

export function findSame<T>(text: string, items: T[], name: (item: T) => string): T | undefined {
  return text.trim() ? items.find((item) => sameProduct(text, name(item))) : undefined;
}

// Zdrobnienie albo przymiotnik to inny produkt: "oliwa"/"oliwki", "olej"/"olejek", "cukier"/"cukierki",
// "kasza"/"kaszanka", "pomidor"/"pomidorowy"
const OTHER_PRODUCT = /^(e?k|ank|ecz|ow[aeyo]|owej|owego|owych|sk|ck)/;

// Ten sam wyraz w innej formie ("karkówka"/"karkówki", "czosnek"/"czosnku"), ale nie zdrobnienie
// ani przymiotnik. To samo robi serwer (same_word() w services/matching.py).
function sameForm(a: string, b: string): boolean {
  if (a === b) return true;
  if (shortForm(a, b)) return true;
  return formsMatch(a, b) || formsMatch(fleeting(a), fleeting(b));
}

function formsMatch(a: string, b: string): boolean {
  if (a === b) return true;
  if (!sameWord(a, b)) return false;
  let common = 0;
  while (common < Math.min(a.length, b.length) && a[common] === b[common]) common++;
  const restA = a.slice(common);
  const restB = b.slice(common);
  return !(
    (OTHER_PRODUCT.test(restA) && !restB.includes("k")) ||
    (OTHER_PRODUCT.test(restB) && !restA.includes("k"))
  );
}

// Ruchome "e": "czosnek" -> "czosnk" (jak w "czosnku"), "jajek" -> "jajk" (jak w "jajka"),
// "ogórek" -> "ogork" (jak w "ogórki")
function fleeting(word: string): string {
  return word.replace(/([^aeiouy])e([kc])$/, "$1$2");
}

// Po zdjęciu ogonków "mak" i "mąka" mają tę samą podstawę - łączymy tylko formy jednego wyrazu
const AMBIGUOUS: Record<string, string[][]> = { mak: [["maka", "maki", "make"], ["mak", "maku"]] };

// Krótkie wyrazy różniące się samą końcówką: "ser"/"sera", "mąka"/"mąki", "sól"/"soli", "feta"/"fety"
function shortForm(a: string, b: string): boolean {
  const baseA = a.replace(/[aeiouy]$/, "");
  const baseB = b.replace(/[aeiouy]$/, "");
  if (baseA !== baseB || baseA.length < 3) return false;
  const groups = AMBIGUOUS[baseA];
  return groups ? groups.some((forms) => forms.includes(a) && forms.includes(b)) : true;
}

// Rodzaj produktu przed marką albo odmianą: "serek almette", "ser feta", "jogurt skyr", "ryż basmati"
const KINDS = new Set(
  "ser sera serek serka serki jogurt jogurtu makaron makaronu kasza kaszy ryz ryzu maka maki piwo piwa wino wina".split(" "),
);

// Czy produkt ze spiżarni wystarczy na składnik przepisu. Pierwszy wyraz (sam produkt) ten sam,
// a pozostałe wyrazy z `have` są gdzieś w `needed`: "karkówka" na "karkówki wieprzowej",
// "ser" na "ser żółty". Ale "ser" nie na "serek", "oliwa" nie na "oliwki", "papryka słodka"
// nie na "paprykę". To samo robi serwer (covers() w services/matching.py).
export function covers(have: string, needed: string): boolean {
  // "śmietana 18%" nie wystarczy na "śmietanę 30%" (bez procentów po którejś stronie - wystarczy)
  const percentHave = percents(have);
  const percentNeeded = percents(needed);
  if (percentHave.length && percentNeeded.length && !percentHave.some((p) => percentNeeded.includes(p))) return false;
  const general = productWords(have);
  const specific = productWords(needed);
  if (containsAll(general, specific)) return true;
  // "almette" w domu pokrywa "serek almette", "feta" - "ser feta", "spaghetti" - "makaron spaghetti"
  // ale nie "makaron do rosołu" ani "ser z fetą" - tam po rodzaju stoi "do"/"z"
  const raw = fold(needed)
    .replace(/\(.*?\)/g, " ")
    .split(/[^a-z0-9]+/)
    .filter((w) => w && !UNITS.has(w) && !/^\d/.test(w));
  return (
    specific.length > 1 &&
    KINDS.has(specific[0]) &&
    raw.length > 1 &&
    !FILLER.has(raw[1]) &&
    containsAll(general, specific.slice(1))
  );
}

// "30%" -> ["30"], "3,2%" -> ["3.2"], "12-18%" -> ["12", "18"]
function percents(text: string): string[] {
  return [...text.matchAll(/(\d+(?:[.,]\d+)?)(?:\s*[-–]\s*(\d+(?:[.,]\d+)?))?\s*%/g)].flatMap((m) =>
    [m[1], m[2]].filter(Boolean).map((n) => String(Number(n.replace(",", ".")))),
  );
}

function containsAll(general: string[], specific: string[]): boolean {
  if (!general.length || !specific.length || !sameForm(general[0], specific[0])) return false;
  const left = specific.slice(1);
  for (const word of general.slice(1)) {
    const at = left.findIndex((other) => sameForm(word, other));
    if (at < 0) return false;
    left.splice(at, 1);
  }
  return true;
}

// Jeden człon składnika; "masło lub margaryna" - wystarczy jedno
function partInStock(haves: string[], exact: Set<string>, part: string): boolean {
  return part
    .split(/\s+(?:lub|albo)\s+|\s*\/\s*/i)
    .map((option) => option.trim())
    .some((option) => option && (exact.has(fold(option)) || haves.some((have) => covers(have, option))));
}

// Dopisek po przecinku, a nie osobny produkt: "cebula, posiekana", "papryka czerwona, żółta",
// "czosnek, przeciśnięty" - same przymiotniki i imiesłowy
const DESCRIPTION = /(?:[oa]n|[eiy]t|lt|rt|ow|ial)[aeyi]$/;
// Rzeczowniki z taką samą końcówką
const NOT_DESCRIPTION = new Set(["smietana", "mieta", "tarta"]);
function isDescription(part: string): boolean {
  const words = productWords(part);
  return words.length > 0 && words.every((w) => DESCRIPTION.test(w) && !NOT_DESCRIPTION.has(w));
}

// Czy w domu jest wszystko na składnik: "sól i pieprz" (albo "sól, pieprz") wymaga obu. `staples` ("Zawsze w domu")
// liczą się tylko dokładnie: "cukier" nie pokrywa "cukru pudru". To samo robi serwer (in_stock()).
export function inStock(haves: string[], needed: string, staples: string[] = []): boolean {
  const exact = new Set(staples.map(fold));
  if (exact.has(fold(needed))) return true;
  const parts = needed
    .replace(/\(.*?\)/g, " ")
    // Przecinek dziesiętny ("mleko 3,2%") niczego nie dzieli
    .split(/\s*,(?!\d)\s*|\s+(?:i|oraz)\s+/i)
    .filter((part, i) => part.trim() && !(i > 0 && isDescription(part)));
  if (parts.length > 1) return parts.every((part) => partInStock(haves, exact, part));
  return partInStock(haves, exact, parts.length === 1 ? parts[0] : needed);
}

// Miary kuchenne i opakowania - przy sortowaniu liczy się produkt, nie "łyżka" czy "puszka"
const MEASURES = new Set(["puszka", "puszki", "puszek", "sloik", "sloiki", "sloikow", "szklanka", "szklanki", "lyzka", "lyzki",
  "lyzek", "lyzeczka", "lyzeczki", "peczek", "peczki", "zabek", "zabki", "kostka", "kostki", "garsc", "szczypta", "butelka", "butelki"]);

// Kolejność w dziale sklepu: alfabetycznie po nazwie produktu, bez ilości ("2 pomidory" przy "pomidorach"),
// po polsku (Ś po S, Ż po Z)
export function byProduct(a: string, b: string): number {
  const key = (text: string) => {
    const words = text.toLowerCase().replace(/\(.*?\)/g, " ").split(/[^\p{L}\p{N}]+/u).filter(Boolean);
    const product = words.filter((w) => !/^\d/.test(w) && !UNITS.has(fold(w)) && !MEASURES.has(fold(w)) && !/^x\d+$/.test(w));
    return (product.length ? product : words).join(" ");
  };
  return key(a).localeCompare(key(b), "pl") || a.localeCompare(b, "pl");
}

// Ten sam tekst bez wielkości liter, ogonków i spacji - takie pozycje serwer łączy sam (shopping.tidy)
export function sameText(a: string, b: string): boolean {
  return fold(a).split(/\s+/).filter(Boolean).join(" ") === fold(b).split(/\s+/).filter(Boolean).join(" ");
}

// Produkty z "W domu" zużyte w przepisie (do usunięcia po "Ugotowane!"). Wystarczy jeden człon
// składnika: "sól" w domu jest zużyta w "sól i pieprz", "masło" w "masło lub margaryna".
export function usedFromPantry(pantry: string[], ingredients: string[]): string[] {
  const parts = ingredients
    .flatMap((name) => [name, ...name.replace(/\(.*?\)/g, " ").split(/\s*,(?!\d)\s*|\s+(?:i|oraz|lub|albo)\s+|\s*\/\s*/i)])
    .map((part) => part.trim())
    .filter(Boolean);
  return pantry.filter((have) => parts.some((part) => covers(have, part)));
}
