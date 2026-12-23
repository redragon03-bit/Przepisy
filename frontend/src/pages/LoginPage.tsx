import { useState } from "react";
import { api, ApiError } from "../api";

// Brak sieci i awaria serwera to nie złe hasło - bez tego można szukać winy w haśle, choć jest dobre
function loginError(e: unknown): string {
  const status = e instanceof ApiError ? e.status : 0;
  if (status === 0) return "Brak połączenia. Sprawdź internet i to, czy Tailscale jest włączony.";
  // 500 bez opisu z serwera; złe hasło (401), za dużo prób (429) i aktualizacja dodatku (502-504) mają własny tekst
  return status === 500 ? "Serwer zgłosił błąd (500). Spróbuj za chwilę." : (e as ApiError).message;
}

export default function LoginPage({ onLogin }: { onLogin: () => Promise<void> }) {
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      await api.login(name, password);
      await onLogin();
    } catch (err) {
      setError(loginError(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <form className="page login" onSubmit={submit}>
      <h1>🐉 Smocza strawa</h1>
      <input
        value={name}
        onChange={(e) => setName(e.target.value)}
        placeholder="Nazwa konta"
        autoComplete="username"
        autoCapitalize="none"
        autoFocus
      />
      <input
        type="password"
        value={password}
        onChange={(e) => setPassword(e.target.value)}
        placeholder="Hasło"
        autoComplete="current-password"
      />
      {error && <p className="error">{error}</p>}
      <button className="primary" disabled={busy}>
        {busy ? "Loguję…" : "Zaloguj"}
      </button>
    </form>
  );
}
