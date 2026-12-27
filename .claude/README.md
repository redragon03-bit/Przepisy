# Skille i agenci Claude Code dla projektu Przepisy

Claude Code wczytuje je automatycznie, gdy pracuje w tym repozytorium.

## Skille (`/nazwa` albo Claude sam je wybiera)

| Skill | Kiedy |
|---|---|
| `wydanie-dodatku` | każda zmiana, która ma trafić do HA: wersja, PR, obraz Docker, aktualizacja dodatku |
| `sprawdz-przed-pushem` | przed pushem i przy czerwonym CI |
| `diagnoza-ha` | coś nie działa między aplikacją a Home Assistant / Tailscale |
| `poprawka-ui-iphone` | błąd lub nowy element ekranu na iPhonie |
| `analiza-aplikacji` | analiza luk i plan zmian z priorytetami P1-P3 |
| `zespol-ui` | orkiestrator: poprawki UI przez zespół agentów, od zgłoszenia do PR; scalenie i aktualizacja w HA po zgodzie Darka |
| `testy-pytest` | jak pisać testy backendu: fixture `client`, podmiana AI i internetu, parametryzacja, przypadki brzegowe (z ECC, MIT) |
| `przeglad-bezpieczenstwa` | lista kontrolna bezpieczeństwa zmiany przed PR i wydaniem: publiczne repo, logowanie, `owned()`, SSRF, pliki, XSS, zależności (z ECC, MIT) |
| `zmiana-bazy` | nowa kolumna, tabela albo indeks; skrypt sprawdza aktualizację bazy z poprzedniej wersji |
| `zmiana-ai` | polecenia, format odpowiedzi, dostawcy, limity czasu i statystyki AI |
| `gazetki-promocje` | czytanie gazetek, daty, ceny, zdjęcia i dopasowanie promocji |
| `skan-konfiguracji-agentow` | ręczny skan `.claude/`, hooków, ról i zasad jak AgentShield z ECC, bez instalowania; ocena A–F |

Trzy skille wyżej to adaptacje z pakietu ECC (licencja MIT): `skills/LICENCJA-ECC.md`.

## Agenci (osobne „okna” do zadań pobocznych)

| Agent | Co robi |
|---|---|
| `recenzent-zmian` | sprawdza diff względem zasad projektu (wersja, typy API, limity czasu AI, HA, UI) |
| `tester-iphone` | uruchamia aplikację i przechodzi scenariusz w widoku iPhone 13, robi zrzuty |
| `diagnosta-ha` | tylko czyta logi i stan HA, zwraca diagnozę |
| `budowniczy-ui` | robi jedno zadanie UI w osobnym worktree: test e2e, zmiana, zrzuty, commit |
| `straznik-weryfikacji` | bramka: wszystkie kontrole z CI + analiza diffu, PASS/FAIL, niczego nie poprawia |
| `audytor-bezpieczenstwa` | tylko czyta: sekrety i dane domu, logowanie, tokeny, wstrzyknięcia, hooki i uprawnienia; raport do pliku |

Której roli i skilla użyć do danej prośby, kto sprawdza, na co czekać na „OK” Darka i które role idą
przez `hc` w osobnym terminalu: `CLAUDE.md`, sekcja „Kto za co odpowiada”. Tu są tylko opisy; gdy coś
się różni, obowiązuje `CLAUDE.md`. Żadna rola nie scala PR, nie wdraża i nie uruchamia innych agentów.

## Hooki (`.claude/settings.json`)

| Hook | Co robi |
|---|---|
| `hooks/straz.py` (przed narzędziem) | blokuje `rm -r`, force push, push na main, `reset --hard`, kasowanie danych w bazie, `.env`. Pyta Darka o: każde narzędzie HA poza odczytem, push, scalenie PR i aktualizację dodatku (zawsze, bramka `.git/brama.json` tylko uzupełnia opis), zapis do zasad agentów (`.claude/hooks`, `agents`, `skills`, `commands`, `settings*.json`, `CLAUDE.md`, `CLAUDE.local.md`, `GEMINI.md`, `AGENTS.md`, `.github/copilot-instructions.md`, `.mcp.json`) i konfiguracji gita (`.git/config`, `.git/hooks`, `~/.gitconfig`, `git config`). Narzędzia HA do odczytu to zamknięta lista w `HA_ODCZYT`: nowe narzędzie najpierw pyta. Testy uruchamia też CI |
| `hooks/po_edycji.py` (po edycji) | po zmianie pliku `.py` w backendzie od razu uruchamia ruff |

Testy strażnika: `python3 -m pytest -q .claude/hooks`.

W wątkach w chmurze hooki działają tylko wtedy, gdy podłączył je skrypt startowy środowiska
(`CLAUDE.md`, reguła „Strażnik w chmurze”).

## Reguły, kontekst i ADR

`rules/backend.md` wczytuje się samo przy pracy z backendem i wspólną logiką. Mapa projektu:
`docs/kontekst.md`. Decyzje i ich powody: `docs/adr/index.md`. Ogólne paczki AI kit przychodzą z
konta claude.ai (`docs/adr/ADR-007-paczki-ai-kit-z-konta.md`).
