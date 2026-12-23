// Dane jednej osoby zapamiętane w telefonie (lista zakupów, przepisy offline, czat, plan,
// szkice, postęp gotowania...). Ustawienia urządzenia (motyw, wielkość, powiększenie,
// czytanie na głos) zostają.

type Storage = Pick<globalThis.Storage, "length" | "key" | "getItem" | "setItem" | "removeItem">;

export const PERSONAL_KEYS = [
  "auth-status",
  "shopping-items",
  "shopping-queue",
  "offline-recipes",
  "offline-recipe-list",
  "recent-recipes",
  "chat-messages",
  "plan-suggestion",
  "timers",
  "receipts-enabled",
  "promotions",
  "recipes-list",
  "sections-skipped",
  "recipe-draft",
];
// Klucze z numerem przepisu albo nazwą ekranu
const PERSONAL_PREFIXES = ["screen-cache:", "recipe-draft-", "cooking-step-", "checked-ingredients-", "checked-steps-"];
// Czyje dane są w telefonie: "owner" albo "user:<numer konta>"
const OWNER_KEY = "personal-owner";

export type Person = { authenticated: boolean; is_owner: boolean; user_id?: number | null };

export function personId(status: Person): string {
  return status.is_owner || status.user_id == null ? "owner" : `user:${status.user_id}`;
}

function isPersonal(key: string): boolean {
  return PERSONAL_KEYS.includes(key) || PERSONAL_PREFIXES.some((p) => key.startsWith(p));
}

function personalKeys(storage: Storage): string[] {
  return Array.from({ length: storage.length }, (_, i) => storage.key(i) ?? "").filter(isPersonal);
}

// Czyści też sessionStorage (filtr listy przepisów, stary zapis czatu) - przeżywa przeładowanie
export function forgetPersonal(...storages: Storage[]) {
  for (const storage of storages) {
    for (const key of personalKeys(storage)) storage.removeItem(key);
    storage.removeItem(OWNER_KEY);
  }
}

// Wołane po każdym potwierdzeniu, kto jest zalogowany. Gdy w telefonie są dane innej osoby
// (np. sesja wygasła i zalogował się domownik), usuwa je i zwraca true.
// Po wygaśnięciu sesji tej samej osoby nic nie ginie - też niewysłane zmiany listy zakupów.
// Pierwszy raz po aktualizacji właściciela danych bierzemy z zapamiętanego stanu logowania.
// `offline`: przepisy i ekrany z IndexedDB (offlineStore).
export function claimPersonal(local: Storage, session: Storage, who: string, offline?: Storage): boolean {
  let previous = local.getItem(OWNER_KEY);
  let leftovers = false;
  if (previous === null) {
    try {
      const saved = JSON.parse(local.getItem("auth-status") ?? "null") as Person | null;
      // Stary zapis domownika nie ma numeru konta - wtedy nie zgadujemy (nic nie kasujemy)
      if (saved?.authenticated && (saved.is_owner || saved.user_id != null)) previous = personId(saved);
      // Wylogowanie czyści telefon. Jeśli coś w nim jest, to spóźniona odpowiedź serwera dla
      // poprzedniej osoby zapisała się już po wyczyszczeniu. Pusta lista ("[]") to nie dane.
      const left = (storage?: Storage) =>
        !!storage && personalKeys(storage).some((key) => key !== "auth-status" && storage.getItem(key) !== "[]");
      leftovers = saved?.authenticated === false && (left(local) || left(session) || left(offline));
    } catch {
      // zepsuty zapis - traktujemy jak brak
    }
  }
  const changed = leftovers || (previous !== null && previous !== who);
  if (changed) forgetPersonal(local, session);
  local.setItem(OWNER_KEY, who);
  return changed;
}
