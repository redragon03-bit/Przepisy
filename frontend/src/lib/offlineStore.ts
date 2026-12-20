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
// Tyle czekamy na otwarcie i wczytanie bazy; Safari potrafi czasem zawiesić IndexedDB -
// wtedy zostajemy przy localStorage, zamiast wisieć na ekranie ładowania
const OPEN_TIMEOUT_MS = 2500;
// Znacznik w localStorage: dane osoby trzeba usunąć z bazy, gdy znowu da się ją otworzyć
// (wylogowanie albo zmiana osoby wypadła, gdy baza nie działała)
const CLEAR_FLAG = "offline-store-clear";

// Klucze przenoszone z localStorage przy pierwszym starcie po aktualizacji. Wszystko w bazie
// to dane zalogowanej osoby (patrz PERSONAL_KEYS w personalData.ts).
export function isOfflineKey(key: string): boolean {
  return key === "offline-recipes" || key === "offline-recipe-list" || key.startsWith("screen-cache:");
}

const memory = new Map<string, string>();
let db: IDBDatabase | null = null;
// Ostatni zapis - na niego czekamy przed przeładowaniem strony (wylogowanie)
let lastWrite: Promise<void> = Promise.resolve();

function done(tx: IDBTransaction): Promise<void> {
  return new Promise((resolve, reject) => {
    tx.oncomplete = () => resolve();
    tx.onerror = () => reject(tx.error);
    tx.onabort = () => reject(tx.error);
  });
}

// iOS potrafi zerwać połączenie z bazą po dłuższym pobycie aplikacji w tle ("Connection to
// Indexed Database server lost"). Wtedy otwieramy ją raz jeszcze i ponawiamy zapis.
function write(run: (store: IDBObjectStore) => void) {
  const attempt = async (retry: boolean): Promise<void> => {
    if (!db) return;
    try {
      const tx = db.transaction(STORE, "readwrite");
      run(tx.objectStore(STORE));
      await done(tx);
    } catch {
      if (!retry) return; // np. brak miejsca - dane zostają w pamięci do zamknięcia aplikacji
      try {
        db = await open();
      } catch {
        return;
      }
      await attempt(false);
    }
  };
  lastWrite = lastWrite.then(() => attempt(true));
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

// Usuwa z bazy wszystkie dane osoby (wylogowanie, zmiana osoby). Kończy się po zapisaniu
// zmiany - dopiero wtedy wolno przeładować stronę. Gdy baza nie działa, usunie je przy
// najbliższym otwarciu (dane w localStorage czyści forgetPersonal).
export async function forgetOfflineData(): Promise<void> {
  if (!db) {
    try {
      localStorage.setItem(CLEAR_FLAG, "1");
    } catch {
      // tryb prywatny - baza i tak nie działa
    }
    return;
  }
  memory.clear();
  write((store) => store.clear());
  await lastWrite;
}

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
    req.onsuccess = () => {
      const opened = req.result;
      // Inna karta z nowszą wersją aplikacji chce zmienić bazę - zwalniamy ją
      opened.onversionchange = () => {
        opened.close();
        if (db === opened) db = null;
      };
      resolve(opened);
    };
    req.onerror = () => reject(req.error);
    req.onblocked = () => reject(new Error("blocked"));
  });
}

// Otwiera bazę, wczytuje jej kopię do pamięci i przenosi stare dane z localStorage.
// Nigdy nie kończy się błędem ani nie wisi: w razie kłopotu zostajemy przy localStorage.
export async function openOfflineStore(): Promise<void> {
  if (db || typeof indexedDB === "undefined") return;
  // Po przekroczeniu czasu nic już nie zmieniamy (ani pamięci, ani localStorage)
  let abandoned = false;
  let opened: IDBDatabase | null = null;
  const load = async (): Promise<void> => {
    opened = await open();
    if (abandoned) throw new Error("timeout");
    if (localStorage.getItem(CLEAR_FLAG)) {
      const tx = opened.transaction(STORE, "readwrite");
      tx.objectStore(STORE).clear();
      await done(tx);
      localStorage.removeItem(CLEAR_FLAG);
    }
    const store = opened.transaction(STORE, "readonly").objectStore(STORE);
    const [keys, values] = await Promise.all([request(store.getAllKeys()), request(store.getAll())]);
    const loaded = new Map<string, string>();
    keys.forEach((key, i) => typeof values[i] === "string" && loaded.set(String(key), values[i]));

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
      await done(tx);
    }
    if (abandoned) throw new Error("timeout");
    for (const [key, value] of moved) {
      loaded.set(key, value);
      localStorage.removeItem(key);
    }
    for (const [key, value] of loaded) memory.set(key, value);
    db = opened;
  };
  let timer: ReturnType<typeof setTimeout> | undefined;
  const timeout = new Promise<never>((_, reject) => {
    timer = setTimeout(() => reject(new Error("timeout")), OPEN_TIMEOUT_MS);
  });
  const loading = load();
  try {
    await Promise.race([loading, timeout]);
  } catch {
    abandoned = true;
    db = null;
    memory.clear();
    // Baza otwarta dopiero po czasie nie jest już potrzebna
    loading.then(
      () => undefined,
      () => undefined,
    ).finally(() => (opened as IDBDatabase | null)?.close());
  } finally {
    clearTimeout(timer);
  }
}
