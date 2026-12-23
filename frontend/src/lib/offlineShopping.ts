import { useSyncExternalStore } from "react";
import { api, ApiError, ShoppingItem } from "../api";
import { commitNow, toast } from "./toast";

// Lista zakupów działa też bez internetu (sklep bez zasięgu):
// - ostatnią listę trzymamy w pamięci telefonu i pokazujemy od razu,
// - każdą zmianę najpierw zapisujemy w kolejce, a potem wysyłamy na serwer;
//   bez połączenia zmiany czekają w kolejce i idą, gdy internet wróci.
// Bieżąca lista żyje tutaj, poza ekranem Zakupy. "Cofnij" i odpowiedzi serwera przychodzą po
// kilku sekundach i muszą zmieniać ją taką, jaka jest wtedy, a nie kopię z chwili stuknięcia.
const ITEMS_KEY = "shopping-items";
const QUEUE_KEY = "shopping-queue";

export type Change =
  | { op: "add"; id: number; text: string } // id ujemne = pozycja jeszcze nie zapisana na serwerze
  | { op: "check"; id: number; checked: boolean }
  | { op: "rename"; id: number; text: string }
  | { op: "delete"; id: number }
  | { op: "clear"; onlyChecked: boolean; ids?: number[] }; // ids: co zniknęło (dopisuje makeChange)

function load<T>(key: string, fallback: T): T {
  try {
    return JSON.parse(localStorage.getItem(key) ?? "null") ?? fallback;
  } catch {
    return fallback;
  }
}

function store(key: string, value: unknown) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // tryb prywatny - działa, tylko bez zapamiętania
  }
}

// Numery nadane przez serwer pozycjom dodanym bez internetu (ujemny numer tymczasowy -> prawdziwy)
const realIds = new Map<number, number>();
// Dopisane, które serwer połączył z pozycją już będącą na liście (ten sam tekst). Usunięcie
// takiej kopii nie może skasować tamtej pozycji.
const mergedIds = new Set<number>();

let items = load<ShoppingItem[] | null>(ITEMS_KEY, null);
// Numery pozycji usuniętych przed chwilą: nie widać ich, ale do końca "Cofnij" zostają na liście
let hidden: number[] = [];
let visible = items;
const listeners = new Set<() => void>();

function update(list: ShoppingItem[] | null, hiddenIds: number[]) {
  if (list !== items) store(ITEMS_KEY, list);
  items = list;
  hidden = hiddenIds;
  visible = items && items.filter((i) => !hidden.some((id) => isItem(i, id)));
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

// Lista do pokazania; null = telefon jeszcze jej nie zna
export const currentItems = () => visible;
export const useShoppingItems = () => useSyncExternalStore(subscribe, currentItems);

export const hideItems = (ids: number[]) => update(items, [...hidden, ...ids]);
export const unhideItems = (ids: number[]) => update(items, hidden.filter((id) => !ids.includes(id)));

const pendingChanges = () => load<Change[]>(QUEUE_KEY, []);
// Zmiany zrobione od otwarcia aplikacji, po kolei
const made: Change[] = [];

// Zmiana od razu na liście i w kolejce do wysłania (sendChanges)
export function makeChange(change: Change) {
  if (change.op === "clear") {
    // "Usuń kupione" nałożone jeszcze raz na świeżą listę zabiera tylko te pozycje, a nie kupione później
    const { onlyChecked } = change;
    change = { ...change, ids: (items ?? []).filter((i) => i.checked || !onlyChecked).map((i) => i.id) };
  }
  made.push(change);
  store(QUEUE_KEY, [...pendingChanges(), change]);
  update(applyChange(items ?? [], change), hidden);
}

// Lista z serwera. Zmiany zrobione, odkąd o nią zapytaliśmy, nakładamy jeszcze raz - także te już
// wysłane, bo serwer mógł ułożyć odpowiedź, zanim do niego doszły (haczyk znikał na chwilę)
export async function loadItems(ask: () => Promise<ShoppingItem[]>) {
  const before = made.length;
  const fresh = await ask();
  update(made.slice(before).reduce(applyChange, fresh), hidden);
}

// Dla zmian, które serwer robi sam: dopisanie z przepisu, planu, promocji i "W domu", wysłanie do HA
// i wylogowanie. Najpierw muszą do niego dojść wcześniejsze zmiany listy, także ta czekająca na
// "Cofnij". Inaczej "Wyczyść listę" zabrałoby to, co dopisane po niej.
export async function afterChanges<T>(ask: () => Promise<T>): Promise<T> {
  commitNow();
  // Przy wolnej sieci to potrwa, a bez komunikatu stuknięcie wygląda na nieudane
  if (pendingChanges().length) toast("Wysyłam zmiany listy zakupów…");
  if (!(await sendChanges())) throw new ApiError(0, "Brak połączenia z serwerem - spróbuj jeszcze raz.");
  return ask();
}

let flushing: Promise<boolean> | null = null;

// Wysyła zmiany z kolejki po kolei. Zwraca false, gdy nie ma połączenia (reszta czeka).
export function sendChanges(): Promise<boolean> {
  // Jedno wysyłanie naraz; kolejne wywołanie w trakcie czeka na to samo
  flushing ??= send().finally(() => {
    flushing = null;
  });
  return flushing;
}

async function send(): Promise<boolean> {
  // Kolejkę czytamy na nowo przy każdej zmianie - w trakcie wysyłania mogą dojść kolejne
  // Pozycje, które serwer już miał - po nich poznajemy połączenie z istniejącą
  const known = new Set((items ?? []).filter((i) => i.id > 0).map((i) => i.id));
  for (let change = pendingChanges()[0]; change; change = pendingChanges()[0]) {
    try {
      if (change.op === "add") {
        const saved = await api.addShoppingItem(change.text);
        realIds.set(change.id, saved.id);
        if (known.has(saved.id)) mergedIds.add(change.id);
        known.add(saved.id);
      } else if (change.op === "delete" && mergedIds.has(change.id)) {
        // Usunięta kopia, której na serwerze już nie ma - tamtą pozycję zostawiamy
      } else if (change.op !== "clear") {
        const id = realIds.get(change.id) ?? change.id;
        // Numer usuniętej pozycji serwer może dać następnej dopisanej - to nie będzie połączenie
        if (change.op === "delete") known.delete(id);
        // Ujemny numer = pozycja, której dodanie się nie udało - nie ma czego zmieniać
        if (id > 0 && change.op === "check") await api.setShoppingChecked(id, change.checked);
        if (id > 0 && change.op === "delete") await api.deleteShoppingItem(id);
        if (id > 0 && change.op === "rename") await api.renameShoppingItem(id, change.text);
      } else {
        change.ids?.forEach((id) => known.delete(realIds.get(id) ?? id));
        await api.clearShopping(change.onlyChecked);
      }
    } catch (e) {
      // Brak połączenia, wygasła sesja (401) albo serwer w trakcie aktualizacji (502-504):
      // kolejka czeka na później. Inny błąd (np. pozycja już usunięta) - pomijamy zmianę.
      if (e instanceof ApiError && [0, 401, 502, 503, 504].includes(e.status)) return false;
    }
    store(QUEUE_KEY, pendingChanges().slice(1));
  }
  return true;
}

// Pozycja o tym numerze. Dopisana przed chwilą ma na ekranie numer tymczasowy, a w liście z serwera prawdziwy.
function isItem(item: ShoppingItem, id: number): boolean {
  return item.id === id || item.id === realIds.get(id);
}

function applyChange(list: ShoppingItem[], change: Change): ShoppingItem[] {
  switch (change.op) {
    case "add":
      if (list.some((i) => isItem(i, change.id))) return list;
      return [...list, { id: change.id, text: change.text, recipes: "", checked: false, aisle: "Inne", aisle_order: 99, in_ha: false, promo: "", promos: [] }];
    case "check":
      return list.map((i) => (isItem(i, change.id) ? { ...i, checked: change.checked } : i));
    case "rename":
      // Promocje i dział dobierze serwer od nowa (po odświeżeniu listy)
      return list.map((i) => (isItem(i, change.id) ? { ...i, text: change.text, promo: "", promos: [] } : i));
    case "delete":
      return list.filter((i) => (mergedIds.has(change.id) ? i.id !== change.id : !isItem(i, change.id)));
    case "clear":
      return change.onlyChecked ? list.filter((i) => !change.ids?.some((id) => isItem(i, id))) : [];
  }
}
