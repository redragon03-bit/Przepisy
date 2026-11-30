// Dane jednej osoby zapamiętane w telefonie (lista zakupów, przepisy offline, czat, plan...).
// Ustawienia urządzenia (motyw, wielkość, powiększenie, czytanie na głos) zostają.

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
];
// Zapamiętane ekrany (screen-cache:...) też pokazują dane konta
const PERSONAL_PREFIXES = ["screen-cache:"];
// Kto zapisał dane w telefonie (nazwa konta, puste = właściciel)
const OWNER_KEY = "personal-owner";

export function forgetPersonal(storage: Storage) {
  const keys: string[] = [];
  for (let i = 0; i < storage.length; i++) {
    const key = storage.key(i);
    if (key && (PERSONAL_KEYS.includes(key) || PERSONAL_PREFIXES.some((p) => key.startsWith(p)))) keys.push(key);
  }
  for (const key of keys) storage.removeItem(key);
  storage.removeItem(OWNER_KEY);
}

// Wołane po każdym potwierdzeniu, kto jest zalogowany. Gdy w telefonie są dane innej osoby
// (np. sesja wygasła i zalogował się domownik), usuwa je i zwraca true.
// Po wygaśnięciu sesji tej samej osoby nic nie ginie - też niewysłane zmiany listy zakupów.
export function claimPersonal(storage: Storage, userName: string): boolean {
  const previous = storage.getItem(OWNER_KEY);
  const changed = previous !== null && previous !== userName;
  if (changed) forgetPersonal(storage);
  storage.setItem(OWNER_KEY, userName);
  return changed;
}
