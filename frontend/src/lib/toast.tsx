import { ReactNode, useEffect, useSyncExternalStore } from "react";

// Krótkie komunikaty na dole ekranu (nad paskiem zakładek), wspólne dla całej aplikacji:
// - toast("Zapisane!") - zwykła informacja albo błąd,
// - undoable("Usunięto przepis", commit, undo) - zmiana wykona się za kilka sekund,
//   chyba że użytkownik stuknie "Cofnij" (zamiast pytania "Na pewno?").

const SHOW_MS = 3000;
const UNDO_MS = 5000;

interface Message {
  text: string;
  undo?: () => void;
}

let current: Message | null = null;
let timer: ReturnType<typeof setTimeout> | undefined;
// Zmiana, która wykona się, gdy zniknie bieżący komunikat ("Cofnij" ją odwołuje)
let pending: (() => unknown) | null = null;
const listeners = new Set<() => void>();

function show(message: Message | null) {
  clearTimeout(timer);
  current = message;
  listeners.forEach((listener) => listener());
}

function commit() {
  const change = pending;
  pending = null;
  if (change) (async () => change())().catch((e: Error) => toast(e.message));
}

function close() {
  show(null);
  commit();
}

function open(text: string, ms: number, undo?: () => void) {
  // Nowy komunikat zasłania "Cofnij", więc czekająca zmiana idzie przed nim. Inaczej przepadał
  // jej zegar i usunięcie nie dochodziło do serwera.
  commit();
  const message: Message = { text };
  if (undo)
    message.undo = () => {
      // Drugie stuknięcie, zanim komunikat zniknie z ekranu
      if (current !== message) return;
      pending = null;
      show(null);
      undo();
    };
  show(message);
  timer = setTimeout(close, ms);
}

export function toast(text: string) {
  open(text, SHOW_MS);
}

// `change` null: zmiana jest już zrobiona, "Cofnij" tylko ją odwraca
function undoable(text: string, change: (() => unknown) | null, undo: () => void = () => undefined) {
  open(text, UNDO_MS, undo);
  pending = change;
}

// Uruchamia akcję i pokazuje jej błąd jako komunikat (zamiast cichej porażki)
async function run<T>(action: () => Promise<T>): Promise<T | undefined> {
  try {
    return await action();
  } catch (e) {
    toast((e as Error).message);
    return undefined;
  }
}

// Wykonuje od razu zmianę czekającą na "Cofnij" - przed kolejną zmianą tych samych danych,
// żeby serwer dostał je w takiej kolejności, w jakiej były stuknięcia
export function commitNow() {
  if (pending) close();
}

const toasts = { toast, undoable, run };
export const useToast = () => toasts;

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function ToastProvider({ children }: { children: ReactNode }) {
  const message = useSyncExternalStore(subscribe, () => current);

  // Wyjście z aplikacji (np. przełączenie na inną) nie może zgubić zmiany czekającej na "Cofnij"
  useEffect(() => {
    const onHide = () => document.visibilityState === "hidden" && commitNow();
    document.addEventListener("visibilitychange", onHide);
    return () => document.removeEventListener("visibilitychange", onHide);
  }, []);

  return (
    <>
      {children}
      {message && (
        <div className="toast" role="status">
          {message.text}
          {message.undo && (
            <button type="button" className="toast-undo" onClick={message.undo}>
              Cofnij
            </button>
          )}
        </div>
      )}
    </>
  );
}
