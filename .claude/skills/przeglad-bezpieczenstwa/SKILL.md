---
name: przeglad-bezpieczenstwa
description: Lista kontrolna bezpieczeństwa zmiany w aplikacji Przepisy przed PR i wydaniem dodatku - sekrety i dane domu w publicznym repo, logowanie i konta, dostęp do danych innego domownika, pobieranie linków (SSRF), pliki, XSS, SQL, AI, zależności. Używaj przed pushem zmiany w backend/app, frontend/src, Dockerfile albo ha-addon/.
---

<!-- Adaptacja skilla security-review z ECC (https://github.com/affaan-m/ecc), licencja MIT,
     (c) 2026 Affaan Mustafa. Pełny tekst licencji: .claude/skills/LICENCJA-ECC.md -->

# Przegląd bezpieczeństwa zmiany

Szybka lista dla autora zmiany, na diffie `git diff origin/main...HEAD` (plus niezatwierdzone).
Głębszy audyt (logowanie, hasła, tokeny, hooki, `.claude/`) robi rola `audytor-bezpieczenstwa`.
Przy każdym punkcie: OK / ryzyko / błąd, z `plik:linia`.

## 1. Repo jest publiczne
- [ ] Brak tokenów, haseł, kluczy API, adresów (Tailscale, IP domowe, `*.ts.net`), nazw encji
      domu i imion domowników w kodzie, testach, commitach i opisie PR. Szybko:
      `git diff origin/main...HEAD | grep -nEi 'ts\.net|192\.168\.|token=|api_key|sk-|AIza|ghp_'`.
- [ ] Nowe opcje z sekretami idą przez `ha-addon/config.yaml` (typ `password`) albo `.env`,
      nigdy z wartością domyślną; `.env.example` tylko z pustymi albo przykładowymi wartościami.

## 2. Logowanie i dostęp
- [ ] Nowy router ma `dependencies=[Depends(require_auth)]` (albo `require_owner` dla kopii,
      HA, kont, ustawień). Wyjątki bez logowania tylko z tokenem porównywanym przez
      `hmac.compare_digest` (wzór: `routers/calendar.py`).
- [ ] Dane per osoba filtrowane `owned(Model.user_id, user)`: domownik nie widzi i nie zmienia
      cudzych przepisów, planu, spiżarni. Test z drugim kontem.
- [ ] Ciasteczko sesji bez zmian: `httponly=True`, `samesite="lax"`, `secure` przy https.
- [ ] Limit złych logowań (`auth._failures`, `MAX_FAILURES`, `LOCK_SECONDS`) nie osłabiony;
      za proxy adres z `client_address()`, nie z nagłówka podanego przez klienta wprost.

## 3. Dane z zewnątrz
- [ ] Pobieranie linków i obrazków tylko przez `services/fetcher.py` (blokada sieci domowej
      `_only_internet` także po przekierowaniu, limity `MAX_PAGE_BYTES`, `MAX_IMAGE_BYTES`).
      Nowy `httpx.get` z adresem od użytkownika albo z AI = SSRF do HA i routera.
- [ ] Pliki od użytkownika: limit liczby i rozmiaru (wzór `MAX_FILES`, `MAX_FILE_BYTES` w
      `routers/imports.py`), nazwa pliku generowana przez serwer (uuid), a każda ścieżka z nazwą pliku
      sprawdzana wzorcem jak `IMAGE_NAME.fullmatch` w `main.py` (inaczej `../przepisy.db`).
- [ ] Wejście opisane schematem Pydantic (`schemas.py`) z rozsądnymi `max_length`; bez
      `dict`/`Any` z żądania prosto do bazy.
- [ ] SQL tylko przez SQLAlchemy z parametrami; `text(f"...")` z danymi od użytkownika
      zabronione (jedyny `text(f...)` w `database.py` bierze nazwy z kodu, nie z żądania).
- [ ] `subprocess` tylko z listą argumentów, bez `shell=True` (wzór `ytdlp_update.py`:
      `--require-hashes`).
- [ ] Odpowiedź AI traktowana jak dane od obcego: walidacja schematem, bez wykonywania, bez
      wstawiania do polecenia powłoki ani do SQL; linki z AI też przez `fetcher`.

## 4. Frontend (React)
- [ ] Brak `dangerouslySetInnerHTML`, `innerHTML`, `eval`. Teksty przepisów z internetu
      wstawiane jako tekst (React escapuje).
- [ ] Linki z przepisów (`href`) tylko `http(s):`; `target="_blank"` z `rel="noopener"`.
- [ ] Brak tokenów i haseł w `localStorage` (sesja jest w ciasteczku httpOnly).

## 5. Błędy i logi
- [ ] Komunikat dla użytkownika bez stack trace i bez sekretów; szczegóły tylko w logu dodatku.
- [ ] Log nie zawiera hasła, tokenu kalendarza ani klucza AI (`log.warning("...%s", exc)`
      z odpowiedzią HA jest OK, z nagłówkiem `Authorization` nie).

## 6. Zależności i obraz
- [ ] Nowa zależność tylko z uzasadnieniem w PR i przypiętą wersją
      (`requirements*.txt`, `package-lock.json`); w CI `npm ci`.
- [ ] `npm audit --omit=dev` w `frontend` (wynik w PR; wymaga sieci, gdy niedostępne: „nie sprawdzone”). Dla Pythona `pip-audit` nie jest w
      projekcie: nie instaluj go bez zgody Darka, sprawdź ręcznie zmienione pakiety.
- [ ] `Dockerfile`: bez sekretów w `ENV`/`ARG`, bez `curl | sh`.

## 7. Home Assistant
- [ ] Aplikacja woła tylko usługi z opcji (`ha_notify`, `ha_todo_entity`) i sensor planu;
      nowa usługa HA = opis w PR i zgoda Darka.
- [ ] Zmiany `.claude/`, hooków, `CLAUDE.md`, `GEMINI.md`: skill `skan-konfiguracji-agentow`.

## Wynik
Krótko dla Darka: punkty z uwagą (waga, `plik:linia`, co poprawić). Czego nie sprawdzono
(np. `npm audit` bez sieci), napisz wprost „nie sprawdzone”.
