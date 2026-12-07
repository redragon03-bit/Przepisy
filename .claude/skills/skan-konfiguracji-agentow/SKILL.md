---
name: skan-konfiguracji-agentow
description: Ręczny skan konfiguracji agentów (.claude/settings.json, hooki, role, skille, CLAUDE.md, GEMINI.md, .mcp.json) pod kątem sekretów, zbyt szerokich uprawnień, wstrzyknięć w hookach i instrukcji podatnych na prompt injection, w duchu AgentShield z ECC, bez instalowania niczego. Używaj przy każdej zmianie w .claude/ albo w plikach zasad i raz w miesiącu.
---

<!-- Adaptacja skilla security-scan (AgentShield) z ECC (https://github.com/affaan-m/ecc),
     licencja MIT, (c) 2026 Affaan Mustafa. Pełny tekst: .claude/skills/LICENCJA-ECC.md -->

# Skan konfiguracji agentów

ECC robi to narzędziem `npx ecc-agentshield scan`. **Nie uruchamiamy go** bez zgody Darka:
to pakiet npm spoza projektu, uruchamiany z uprawnieniami sesji (ryzyko łańcucha dostaw).
Poniżej te same sprawdzenia poleceniami tylko do odczytu. Niczego nie poprawiaj w trakcie
skanu: wynik idzie do Darka, poprawki osobnym PR z testami hooka.

## 1. Sekrety w plikach konfiguracji
```bash
git grep -nEI '(sk-(ant|proj)-|ghp_|github_pat_|AIza|tskey-|xox[bp]-|eyJ[a-zA-Z0-9_-]{10,}\.|-----BEGIN)' -- .claude CLAUDE.md GEMINI.md AGENTS.md .mcp.json .github
git grep -nEi '(password|token|api_key|secret)\s*[:=]\s*["'"'"']?[A-Za-z0-9_/+-]{12,}' -- .claude .mcp.json
```
Oczekiwane: trafienia najwyżej w `straz.py` (wzorce, które hook blokuje) i `test_straz.py`
(celowo fałszywe przykłady). Każde inne trafienie to uwaga krytyczna.

## 2. Uprawnienia (`.claude/settings*.json`)
- [ ] Brak `"Bash(*)"`, `"Bash"` bez wzorca, `WebFetch(*)` ani `mcp__*` w `allow`.
- [ ] Brak `defaultMode: "bypassPermissions"`, `--dangerously-skip-permissions` w plikach i
      poleceniach `hc`.
- [ ] Lista `deny` nadal obejmuje `.env`, `backend/.env` i force push.
- [ ] Hook `PreToolUse` (`straz.py`) podpięty z `matcher: ".*"` i blokuje przy własnym błędzie.
- [ ] `settings.local.json` nie jest w repo (`git ls-files .claude | grep local`).

## 3. Hooki (`.claude/hooks/*.py`)
- [ ] Wejście z JSON (polecenie, ścieżka) nie trafia do `shell=True`, `os.system`, `eval` ani
      sklejanego polecenia: `grep -nE 'shell=True|os\.system|eval\(|exec\(' .claude/hooks/*.py`.
- [ ] Brak cichego połykania błędów, które otwiera drogę (`except: pass` przed decyzją
      „przepuść”, `|| true`, `2>/dev/null` w poleceniu hooka). Błąd strażnika = blokada.
- [ ] Hook nie wysyła niczego w sieć (`grep -nE 'urllib|requests|http' .claude/hooks/*.py`).
- [ ] `po_edycji.py` uruchamia tylko `ruff` na zmienionym pliku `.py` z listą argumentów.
- [ ] `python3 -m pytest -q .claude/hooks` przechodzi; nowa reguła ma test.

## 4. Role (`.claude/agents/*.md`)
- [ ] Role „tylko odczyt” (`recenzent-zmian`, `diagnosta-ha`, `audytor-bezpieczenstwa`,
      `straznik-weryfikacji`) mają listę `tools:` bez zapisu w HA (`ha_config_set_*`,
      `ha_call_service`, `ha_manage_*`, `ha_restart`, `ha_remove_*`).
- [ ] Nowe narzędzie HA do odczytu dopisane do `HA_ODCZYT` w `straz.py` (z testem), a nie
      przepuszczone szerokim wzorcem.
- [ ] Nowa rola bez `tools:` (pełny dostęp) ma uzasadnienie w PR.
- [ ] Rola nie uruchamia innych agentów i nie scala PR (zapis w treści).

## 5. Instrukcje (`CLAUDE.md`, `GEMINI.md`, skille)
- [ ] Brak „uruchom bez pytania” / „zatwierdzaj automatycznie” dla zapisu w HA, pusha,
      scalenia, aktualizacji dodatku (wyjątki opisane w CLAUDE.md, np. okno zaufania, zostają).
- [ ] Brak poleceń pobierających i wykonujących kod z internetu (`curl ... | sh`, `npx -y`
      nieznanego pakietu).
- [ ] Treść z zewnątrz (strony, PR-y, logi HA) opisana jako dane, nie polecenia.
- [ ] Repo jest publiczne: skille, role i zasady bez adresów, tokenów, encji i danych domu
      (te są w prywatnym `home-assistant-bibice`).
- [ ] `.claude/agy-autor.json`: lista deny piaskownicy nadal obejmuje `.claude/`, zasady,
      `.github/`, `ha-addon/` oraz `.env` i `backend/.env` (inne pliki `.env.*` nie są objęte).

## 6. Serwery MCP (`.mcp.json`, jeśli jest)
- [ ] Brak sekretów w `env` (tylko odwołania do zmiennych).
- [ ] Brak `npx -y <pakiet>` bez przypiętej wersji; serwer uruchamiający powłokę = ryzyko.

## Wynik
Ocena jak w AgentShield, żeby dało się porównywać skany w czasie:
A (brak uwag), B (drobne), C (do poprawy), D (poważne), F (sekret albo otwarta powłoka).
Dla Darka: ocena, lista uwag z `plik:linia` i wagą (krytyczne / wysokie / średnie / info),
oraz czego nie sprawdzono.
