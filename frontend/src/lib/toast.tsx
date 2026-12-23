import { createContext, ReactNode, useContext, useEffect, useState } from "react";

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

interface Toasts {
  toast: (text: string) => void;
  // `commit` null: zmiana jest już zrobiona, "Cofnij" tylko ją odwraca
  undoable: (text: string, commit: (() => unknown) | null, undo?: () => void) => void;
  // Uruchamia akcję i pokazuje jej błąd jako komunikat (zamiast cichej porażki)
  run: <T>(action: () => Promise<T>) => Promise<T | undefined>;
  // Wykonuje od razu zmianę czekającą na "Cofnij" - przed kolejną zmianą tych samych danych,
  // żeby serwer dostał je w takiej kolejności, w jakiej były stuknięcia
  commitNow: () => void;
}

const ToastContext = createContext<Toasts | null>(null);

export function useToast(): Toasts {
  const toasts = useContext(ToastContext);
  if (!toasts) throw new Error("useToast działa tylko wewnątrz ToastProvider");
  return toasts;
}

function createToasts(display: (message: Message | null) => void): Toasts {
  let current: Message | null = null;
  let timer: ReturnType<typeof setTimeout> | undefined;
  // Zmiana, która wykona się, gdy zniknie bieżący komunikat ("Cofnij" ją odwołuje)
  let pending: (() => unknown) | null = null;

  const show = (message: Message | null) => {
    clearTimeout(timer);
    current = message;
    display(message);
  };

  const commit = () => {
    const change = pending;
    pending = null;
    if (change) (async () => change())().catch((e: Error) => open(e.message, SHOW_MS));
  };

  const close = () => {
    show(null);
    commit();
  };

  const open = (text: string, ms: number, undo?: () => void) => {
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
  };

  return {
    toast: (text) => open(text, SHOW_MS),
    undoable: (text, change, undo = () => undefined) => {
      open(text, UNDO_MS, undo);
      pending = change;
    },
    run: async (action) => {
      try {
        return await action();
      } catch (e) {
        open((e as Error).message, SHOW_MS);
        return undefined;
      }
    },
    commitNow: () => {
      if (pending) close();
    },
  };
}

export function ToastProvider({ children }: { children: ReactNode }) {
  const [message, setMessage] = useState<Message | null>(null);
  const [toasts] = useState(() => createToasts(setMessage));

  // Wyjście z aplikacji (np. przełączenie na inną) nie może zgubić zmiany czekającej na "Cofnij"
  useEffect(() => {
    const onHide = () => document.visibilityState === "hidden" && toasts.commitNow();
    document.addEventListener("visibilitychange", onHide);
    return () => document.removeEventListener("visibilitychange", onHide);
  }, [toasts]);

  return (
    <ToastContext.Provider value={toasts}>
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
    </ToastContext.Provider>
  );
}
