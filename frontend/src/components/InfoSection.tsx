import { useEffect, useState } from "react";
import { api, AuthStatus, PrepReminder } from "../api";
import { useToast } from "../lib/toast";

const AI_NAMES: Record<string, string> = { anthropic: "Claude", gemini: "Gemini", xai: "Grok", groq: "Groq", mistral: "Mistral" };

/** Dostawcy AI po kolei, np. "Claude → Gemini (2 klucze)"; pusty napis, gdy AI wyłączone. */
export function aiProviders(auth: AuthStatus): string {
  return auth.ai_providers.map((p) => (p === "gemini" && auth.gemini_keys > 1 ? `Gemini (${auth.gemini_keys} klucze)` : AI_NAMES[p] ?? p)).join(" → ");
}

/** Ustawienia → Informacje: AI, Home Assistant, połączenie, kalendarz. */
export default function InfoSection({ auth }: { auth: AuthStatus }) {
  const { toast, run } = useToast();
  const owner = auth.is_owner;
  const ai = aiProviders(auth);
  const [reminder, setReminder] = useState<PrepReminder | null>(null);

  useEffect(() => {
    if (owner && auth.notify_enabled) api.prepReminder().then(setReminder, () => undefined);
  }, [owner, auth.notify_enabled]);

  // Adres z tokenem - kalendarz pobiera go sam, bez logowania. `app` = adres do linków w wydarzeniach.
  const copyCalendar = async (reset = false) => {
    const link = await run(() => (reset ? api.resetCalendarLink() : api.calendarLink()));
    if (!link) return;
    const url = `${location.origin}${link.path}&app=${encodeURIComponent(location.origin)}`;
    try {
      await navigator.clipboard.writeText(url);
      toast(reset ? "Nowy adres skopiowany. Wklej go w kalendarzu HA." : "Skopiowano adres kalendarza.");
    } catch {
      window.prompt("Adres kalendarza:", url);
    }
  };

  // Gdy adres wyciekł: nowy token, stary adres przestaje działać (bez zmiany hasła)
  const resetCalendar = () => {
    if (window.confirm("Stary adres kalendarza przestanie działać i trzeba będzie wkleić nowy w Home Assistant. Zmienić adres?")) {
      void copyCalendar(true);
    }
  };

  return (
    <>
      {reminder?.available && (
        <section className="box">
          <label className="toggle switch-row">
            <span className="grow">
              Przypomnienie dzień wcześniej
              <span className="muted small block">
                O 20:00 powiadomienie z Home Assistant, gdy przepis z planu na jutro trzeba zacząć wieczorem (namoczyć, zamarynować, rozmrozić).
              </span>
            </span>
            <input
              type="checkbox"
              role="switch"
              className="switch"
              checked={reminder.enabled}
              onChange={async (e) => {
                const next = await run(() => api.setPrepReminder(e.target.checked));
                if (next) setReminder(next);
              }}
              aria-label="Przypomnienie dzień wcześniej"
            />
          </label>
        </section>
      )}
      <section className="box small">
        <p>AI (pytane po kolei): {ai ? ai + " ✅" : "wyłączone (brak klucza API)"}</p>
        {owner && <p>Home Assistant: {auth.ha_enabled ? "wysyłanie listy zakupów działa ✅" : "nie skonfigurowane"}</p>}
        {owner && <p>Powiadomienia z minutników: {auth.notify_enabled ? "przez Home Assistant ✅" : "wyłączone (opcja ha_notify dodatku)"}</p>}
        <p>
          Połączenie:{" "}
          {window.isSecureContext ? "https ✅" : "http – bez pracy offline i bez utrzymywania włączonego ekranu (patrz README, HTTPS)"}
        </p>
        {owner && (
          <p>
            Plan posiłków jako kalendarz (HA, Google, iPhone):{" "}
            <button type="button" className="link" onClick={() => void copyCalendar()}>
              kopiuj adres
            </button>
            {" · "}
            <button type="button" className="link" onClick={resetCalendar}>
              zmień adres
            </button>
          </p>
        )}
        <p className="muted">Na iPhonie: w Safari stuknij „Udostępnij” → „Do ekranu początkowego”, żeby mieć aplikację jako ikonę.</p>
      </section>
    </>
  );
}
