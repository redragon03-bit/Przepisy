// Większe dane zapamiętane w telefonie (przepisy offline, lista przepisów, ostatnie wyniki
// ekranów, promocje) trzymamy w IndexedDB, a nie w localStorage. Safari daje localStorage
// tylko ok. 5 MB na całą aplikację i po przepełnieniu przestaje zapisywać wszystko naraz,
// także kolejkę zakupów offline i minutniki. IndexedDB ma dużo większy limit.
//
// Działa jak localStorage (te same metody, wartości jako tekst), więc reszta aplikacji się
// nie zmienia. Odczyt jest natychmiastowy z kopii w pamięci, zapis idzie do IndexedDB w tle.
// Kopię wczytujemy raz przy starcie (openOfflineStore w main.tsx), zanim cokolwiek się narysuje.
// Bez IndexedDB (stara przeglądarka, błąd Safari) wszystko działa jak dawniej na localStorage.

const DB_NAME = "smocza-strawa";
const STORE = "dane";
// Tyle czekamy na otwarcie bazy; Safari potrafi czasem zawiesić otwarcie - wtedy localStorage
const OPEN_TIMEOUT_MS = 1500;

// Klucze przenoszone z localStorage przy pierwszym starcie po aktualizacji
export function isOfflineKey(key: string): boolean {
  return key === "offline-recipes" || key === "offline-recipe-list" || key.startsWith("screen-cache:");
}

const memory = new Map<string, string>();
let db: IDBDatabase | null = null;

function write(run: (store: IDBObjectStore) => void) {
  if (!db) return;
  try {
    const tx = db.transaction(STORE, "readwrite");
    run(tx.objectStore(STORE));
    // Brak miejsca albo inny błąd zapisu: dane zostają w pamięci do zamknięcia aplikacji
    tx.onerror = (e) => e.preventDefault();
  } catch {
    // baza zamknięta przez przeglądarkę - jak wyżej
  }
}

export const offlineStore: Pick<Storage, "length" | "key" | "getItem" | "setItem" | "removeItem"> = {
  get length() {
    return db ? memory.size : localStorage.length;
  },
  key(index: number) {
    return db ? ([...memory.keys()][index] ?? null) : localStorage.key(index);
  },
  getItem(key: string) {
    if (!db) return localStorage.getItem(key);
    return memory.get(key) ?? null;
  },
  setItem(key: string, value: string) {
    if (!db) return localStorage.setItem(key, value);
    memory.set(key, value);
    write((store) => store.put(value, key));
  },
  removeItem(key: string) {
    if (!db) return localStorage.removeItem(key);
    memory.delete(key);
    write((store) => store.delete(key));
  },
};

function request<T>(req: IDBRequest<T>): Promise<T> {
  return new Promise((resolve, reject) => {
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

function open(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, 1);
    req.onupgradeneeded = () => req.result.createObjectStore(STORE);
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
    req.onblocked = () => reject(new Error("blocked"));
  });
}

// Otwiera bazę, wczytuje jej kopię do pamięci i przenosi stare dane z localStorage.
// Nigdy nie kończy się błędem: w razie kłopotu zostajemy przy localStorage.
export async function openOfflineStore(): Promise<void> {
  if (db || typeof indexedDB === "undefined") return;
  let timedOut = false;
  let opened: IDBDatabase | null = null;
  let timer: ReturnType<typeof setTimeout> | undefined;
  try {
    const opening = open();
    // Baza otwarta dopiero po czasie nie jest już potrzebna
    opening.then((late) => timedOut && late.close(), () => undefined);
    const timeout = new Promise<never>((_, reject) => {
      timer = setTimeout(() => {
        timedOut = true;
        reject(new Error("timeout"));
      }, OPEN_TIMEOUT_MS);
    });
    opened = await Promise.race([opening, timeout]);
    clearTimeout(timer);
    const store = opened.transaction(STORE, "readonly").objectStore(STORE);
    const [keys, values] = await Promise.all([request(store.getAllKeys()), request(store.getAll())]);
    keys.forEach((key, i) => typeof values[i] === "string" && memory.set(String(key), values[i]));

    // Przeniesienie z localStorage: najpierw zapis w bazie, dopiero potem usunięcie starego
    const moved: [string, string][] = [];
    for (let i = 0; i < localStorage.length; i++) {
      const key = localStorage.key(i);
      const value = key && isOfflineKey(key) ? localStorage.getItem(key) : null;
      if (key && value !== null) moved.push([key, value]);
    }
    if (moved.length) {
      const tx = opened.transaction(STORE, "readwrite");
      for (const [key, value] of moved) tx.objectStore(STORE).put(value, key);
      await new Promise<void>((resolve, reject) => {
        tx.oncomplete = () => resolve();
        tx.onerror = () => reject(tx.error);
        tx.onabort = () => reject(tx.error);
      });
      for (const [key, value] of moved) {
        memory.set(key, value);
        localStorage.removeItem(key);
      }
    }
    // Inna karta z nowszą wersją aplikacji chce zmienić bazę - zwalniamy ją
    const current = opened;
    current.onversionchange = () => {
      current.close();
      if (db === current) db = null;
    };
    db = current;
  } catch {
    clearTimeout(timer);
    opened?.close();
    memory.clear();
    db = null;
  }
}
