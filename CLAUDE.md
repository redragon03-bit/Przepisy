@GEMINI.md

## Dwa tryby pracy: Herdr i szybki

Na początku sprawdź, gdzie działasz: `command -v hc`.

- **Tryb Herdr** (laptop Darka, `hc` jest): pełny przebieg z „Praca zespołowa” i
  „Kto za co odpowiada” poniżej. To domyślna droga dla większych zmian.
- **Szybki tryb** (`hc` nie ma: Claude desktop, claude.ai, sesja w chmurze). Darek zleca coś na
  szybko z telefonu. Wtedy:
  1. Pracuj według GEMINI.md: gałąź `feature/<nazwa>` od `origin/main`, wersja dodatku według
     „Wydanie nowej wersji dodatku” (punkty 1–4).
  2. Uruchom te kontrole z „Kontrole przed pushem”, które się da (w chmurze na Linuksie backend
     i e2e zwykle działają). Czego nie da się uruchomić, napisz wprost.
  3. Zamiast `agy` i Copilota zrób przegląd wewnętrznym subagentem `recenzent-zmian`, a przy
     zmianach bezpieczeństwa, hooków albo `.claude/` także `audytor-bezpieczenstwa`.
  4. Push gałęzi i PR. Gdy `gh pr create` nie działa (np. brak GraphQL), użyj
     `gh api repos/redragon03-bit/Przepisy/pulls -f title=... -f head=<gałąź> -f base=main -f body=...`.
  5. Na górze opisu PR dodaj linię `⚠️ Szybki tryb: bez recenzji agy/Copilota` i wypisz
     kontrole, których nie uruchomiono.
  6. Nie scalaj i nie aktualizuj dodatku sam. Darek zdecyduje: scali po zielonym CI albo zleci
     recenzję w Herdr. Aktualizację dodatku po jego zgodzie możesz zrobić przez konektor
     Home Assistant, jeśli jest dostępny.

  Ścieżki `C:/...`, `hc`, `agy`, `copilot` i raporty w folderze `Temp` dotyczą tylko trybu Herdr.
- **Praca równoległa.** Darek może zlecać zadania jednocześnie w Herdr i w szybkim trybie.
  Dlatego: każde zadanie na własnej, nowej gałęzi od świeżego `origin/main`; nie dopisuj nic do
  cudzej gałęzi ani cudzego PR, chyba że Darek o to poprosi; przed podbiciem wersji sprawdź
  otwarte PR-y (punkt 2 w „Wydanie nowej wersji dodatku”); gdy otwarty PR zmienia te same
  pliki, napisz to Darkowi przed pushem. Po scaleniu jednego PR drugi zaktualizuj
  (`git fetch origin main` i rebase albo merge) i ponownie uruchom kontrole.
- **Recenzja PR z szybkiego trybu (w Herdr):** gdy Darek prosi o recenzję takiego PR,
  pobierz jego gałąź (`git fetch origin <gałąź>`, osobny worktree albo checkout), zrób punkty 1–4
  z „Praca zespołowa” (diff względem `origin/main`), poprawki pushuj na tę samą gałąź, a linię
  `⚠️ Szybki tryb` w opisie PR zamień na wynik recenzji.

## Praca zespołowa

Jesteś głównym agentem w tym repo. Po każdej zmianie kodu (nie tylko dokumentacji),
zanim zgłosisz Darkowi „gotowe”, zbierz recenzje przez `hc` (Herdr Core,
manual: `hc --skill`). Raporty trafiają do `C:/Users/dariu/AppData/Local/Temp/przepisy-review/`
(najpierw `mkdir -p` tego folderu i usuń stare raporty).

**Kiedy który recenzent:** `agy` (punkt 1) zawsze. Copilota (punkt 2) uruchamiaj tylko przy
większych zmianach: powyżej ok. 100 zmienionych linii (`git diff --stat` względem `main`)
albo przy zmianach bezpieczeństwa i hooków (`.claude/hooks/`, `.claude/settings.json`,
logowanie, hasła, tokeny, uprawnienia). Przy drobnych zmianach wystarczy `agy`, a w
podsumowaniu napisz, że Copilot nie był potrzebny.

1. **Przegląd w Antigravity (`agy`, Gemini).** Uruchom go w nowym terminalu w tle:
   ```sh
   hc run --bg --name review-agy --cwd C:/projekty/Przepisy agy -i "Przejrzyj wynik polecen 'git diff main...HEAD' oraz 'git diff' (niezatwierdzone zmiany). Szukaj: błędów logiki, problemów bezpieczeństwa (XSS, wstrzyknięcia, sekrety albo dane domu w publicznym repo) i problemów UI na iPhonie 13 w Safari/PWA (safe-area, czcionka pól poniżej 16 px, przewijanie, gesty, input type=date). Tylko odczyt: nie zmieniaj plików, nie commituj, nie uruchamiaj innych agentów. Raport zapisz do C:/Users/dariu/AppData/Local/Temp/przepisy-review/agy.md: każda uwaga z plikiem:linią, wagą (błąd/ryzyko/drobiazg) i uzasadnieniem."
   ```
2. **Testy i przypadki brzegowe w Copilot (`copilot`), równolegle z punktem 1** (tylko przy większych zmianach, patrz wyżej), jeśli Copilot
   ma dostępne modele:
   ```sh
   hc run --bg --name review-copilot --cwd C:/projekty/Przepisy copilot "--allow-tool=shell(git:*)" "--allow-tool=read" "--deny-tool=shell(git push)" "--deny-tool=shell(git commit)" "--deny-tool=shell(git reset)" "--deny-tool=shell(git checkout)" "--deny-tool=shell(git switch)" "--deny-tool=shell(git rebase)" "--deny-tool=shell(git merge)" "--deny-tool=shell(git branch)" "--deny-tool=shell(git tag)" "--deny-tool=shell(git stash)" "--deny-tool=shell(git restore)" "--deny-tool=shell(git clean)" "--deny-tool=shell(git rm)" "--deny-tool=shell(git add)" "--deny-tool=shell(git pull)" "--deny-tool=shell(git fetch)" "--deny-tool=shell(git config)" "--deny-tool=shell(git apply)" "--deny-tool=shell(git am)" "--deny-tool=shell(git cherry-pick)" "--deny-tool=shell(git revert)" "--deny-tool=shell(git mv)" "--deny-tool=shell(git worktree)" "--deny-tool=shell(git remote)" "--deny-tool=shell(git submodule)" "--deny-tool=shell(git update-ref)" "--deny-tool=shell(git notes)" "--deny-tool=shell(git gc)" "--deny-tool=shell(git init)" "--deny-tool=shell(git bisect)" "--deny-tool=shell(git difftool)" "--deny-tool=shell(git mergetool)" "--deny-tool=shell(git filter-branch)" "--deny-tool=shell(git update-index)" "--deny-tool=shell(git maintenance)" "--deny-tool=shell(git credential)" "--deny-tool=shell(git hook)" "--deny-tool=shell(git replace)" "--deny-tool=shell(git prune)" "--deny-tool=shell(git repack)" "--deny-tool=shell(git reflog)" "--deny-tool=shell(git send-email)" "--deny-tool=shell(git sparse-checkout)" "--deny-tool=shell(git lfs)" "--deny-tool=shell(git instaweb)" "--deny-tool=write" -i "Sprawdź zmiany z 'git diff main...HEAD': czy testy (pytest, testy frontendu, e2e w frontend/e2e/app.spec.ts) pokrywają zmianę i jakich przypadków brzegowych brakuje (puste dane, brak sieci, długie teksty, polskie znaki, strefy czasowe, podwójne kliknięcie). Tylko odczyt: używaj wyłącznie poleceń gita do odczytu i czytania plików. Uruchamiaj każde polecenie git osobno, bez łączenia średnikiem, && ani potokiem. Nie zmieniaj ani nie twórz plików, nie uruchamiaj innych poleceń ani agentów. Raport podaj tu w odpowiedzi: każda uwaga z plikiem:linią, wagą (błąd/ryzyko/drobiazg) i uzasadnieniem."
   ```
   **Uprawnienia Copilota:** zawsze zwykły tryb (ręczne zatwierdzanie), nigdy `--allow-all`,
   `--yolo`, `--allow-all-tools` ani autopilot. Bez pytania wolno mu odczyt plików i polecenia
   gita (`shell(git:*)`; samo `shell(git)` nie obejmuje podpoleceń), z wyjątkiem poleceń, które zmieniają repo, sieć albo konfigurację albo
   mogą uruchomić kod. Te mają `--deny-tool` i Copilot ich nie uruchomi: push, commit, reset,
   checkout, switch, rebase, merge, branch, tag, stash, restore, clean, rm, add, pull, fetch,
   config, apply, am, cherry-pick, revert, mv, worktree, remote, submodule, update-ref,
   notes, gc, init, bisect, difftool, mergetool, filter-branch, update-index, maintenance,
   credential, hook, replace, prune, repack, reflog, send-email, sparse-checkout, lfs,
   instaweb. Zakaz obejmuje całe podpolecenie, więc np. `git branch --list` i
   `git stash list` też są odmawiane, choć to odczyt. Zapis plików jest zabroniony (`--deny-tool=write`). Listy zakazów nie
   skracaj bez zgody Darka. Raport Copilot podaje na ekranie, odczytaj go przez
   `hc read review-copilot`. Gdy mimo to Copilot poprosi o zgodę (status `blocked`, np. przy
   „Could not fully parse”), przeczytaj całe polecenie na ekranie. Odczytowe polecenia gita
   zatwierdzasz sam, jednorazowo (opcja „Yes”, bez zapamiętywania). Wyjątki, o które pytasz
   Darka: przełączniki `--output` (zapisuje plik), `--ext-diff` i `-c` (mogą uruchomić
   program), polecenia połączone z innymi (`;`, `&&`, `|`, przekierowanie `>`) i każde
   polecenie z listy zakazów. Każdą inną prośbę (inne polecenie, zapis, URL, MCP) przekaż
   Darkowi i nie zatwierdzaj jej sam. Nie obchodź blokad hooka strażnika (`.claude/hooks/straz.py`):
   ani skryptami ustawiającymi zmienne, ani `-ExecutionPolicy Bypass`.
   W treści zadania nie używaj backticków: wewnątrz cudzysłowów bash wykona je jako polecenie.
   Po starcie zrób `hc read review-copilot`. Jeśli widać brak modeli, brak limitu albo brak
   logowania, zamknij go (`hc kill review-copilot; hc rm review-copilot`) i zapisz w
   podsumowaniu, że Copilot był niedostępny. Jeśli `first_message.sent` jest false, najpierw
   przeczytaj ekran (np. okno zaufania folderu) i dopiero wtedy wyślij zadanie, nie wysyłaj go
   w ciemno drugi raz.
   **Okno zaufania folderu** (pokazują je i `agy`, i `copilot` przy pierwszym starcie w repo):
   po zatwierdzeniu (`hc keys <nazwa> enter`) zawsze zrób `hc read <nazwa>` i sprawdź, czy
   treść zadania widać na ekranie i czy agent nad nim pracuje (status `working`). Sam status
   `idle` po oknie zaufania znaczy zwykle, że zadanie nie dotarło. Wtedy wyślij je przez
   `hc send <nazwa> "..."`. Sprawdź też na ekranie, czy narzędzia recenzenta nie są blokowane
   (np. „Denied by preToolUse hook”). Wtedy raport jest pusty, a recenzję trzeba uznać za
   niewykonaną i napisać to Darkowi.
3. **Czekaj i oceniaj krytycznie.** Czekaj przez `hc wait --children all` (timeout to tylko
   przypomnienie, czekaj dalej). Nie używaj `sleep`. Gdy terminal ma status `blocked`,
   przeczytaj jego ekran i zapytaj Darka, nie omijaj tego przez `--force`. Przeczytaj oba
   raporty i każdą uwagę sprawdź w kodzie. Popraw tylko to, co jest słuszne i mieści się w
   zakresie zmiany. Odrzuć uwagi błędne, czysto stylistyczne i takie, które wymagają nowych
   funkcji (te opisz jako propozycje). Po poprawkach uruchom ponownie kontrole z
   „Kontrole przed pushem” w GEMINI.md. Na koniec zamknij recenzentów: `hc kill <nazwa>; hc rm <nazwa>`.
4. **Dopiero potem zgłoś Darkowi „gotowe”**, z krótkim podsumowaniem:
   - co zmieniłeś,
   - **przyjęte** uwagi (kto zgłosił, co poprawiłeś),
   - **odrzucone** uwagi (kto zgłosił, dlaczego odrzuciłeś),
   - czy Copilot był dostępny i czy kontrole przeszły.

## Kto za co odpowiada

Role są opisane w `.claude/agents/` (nazwy plików zostają). Dłuższe role uruchamiasz przez `hc`
w osobnym terminalu, żeby Darek widział je w Herdr (nazwa terminala w nawiasie). Krótkie
sprawdzenia robisz wewnętrznym subagentem (narzędzie Agent). `agy` i Copilot działają
przez `hc` jak w „Praca zespołowa”.

| Sytuacja | Kto | Jak |
| --- | --- | --- |
| zgłoszenie UI na iPhonie (zmiana kodu, test e2e, zrzuty) | `budowniczy-ui` (`ui-iphone-<nazwa>`) | `hc`, osobny worktree; przebieg ze skilla `zespol-ui` |
| odtworzenie błędu, sprawdzenie poprawki UI | `tester-iphone` (`tester`) | `hc` |
| zmiana logowania, haseł, tokenów, hooków, `.claude/` albo uprawnień | `audytor-bezpieczenstwa` (`audytor`) | `hc`, raport `przepisy-review/audyt.md` |
| szybki przegląd diffu przed pushem | `recenzent-zmian` | subagent |
| komplet kontroli z CI przed PR | `straznik-weryfikacji` | subagent |
| coś nie działa między aplikacją a HA | `diagnosta-ha` | subagent (tylko narzędzia HA do odczytu) |
| każda zmiana kodu | `agy` | `hc` (`review-agy`) |
| zmiana ponad ok. 100 linii, bezpieczeństwo albo hooki | Copilot | `hc` (`review-copilot`) |
| scalenie PR i aktualizacja dodatku | Ty, skill `wydanie-dodatku` | **tylko po zgodzie Darka** |

**Uruchamianie roli przez `hc`:**
```sh
hc run --bg --name audytor --cwd C:/projekty/Przepisy claude --agent audytor-bezpieczenstwa "<zadanie>. Nie uruchamiaj innych agentów."
```
- `tester` tak samo, z `--agent tester-iphone`.
- Tryb uprawnień: rola dziedziczy domyślny tryb Darka (teraz auto). Nie podawaj
  `--dangerously-skip-permissions` ani `--permission-mode bypassPermissions`. Hook strażnika i lista
  `tools:` z pliku roli działają także w terminalu `hc`.
- `ui-iphone-<nazwa>` (osobna nazwa dla każdego zadania, żeby równoległe terminale nie kolidowały):
  najpierw `git fetch origin main` i worktree poza repo
  (`git worktree add ../Przepisy-wt/<nazwa> -b feature/<nazwa> origin/main`), potem `--cwd` na ten katalog i `--agent budowniczy-ui`. Zadanie podaj w formacie z pliku roli. Worktree usuń po scaleniu, bez `--force`.
- Przed startem `mkdir -p` folderu raportów i usuń stary raport tej roli. W treści zadania nie używaj
  backticków ani znaku dolara (w podwójnych cudzysłowach bash wykona `$(...)` i rozwinie zmienne). Po starcie `hc read <nazwa>`, jak przy recenzentach
  (okno zaufania folderu, czy zadanie dotarło). Czekasz przez `hc wait`, wynik czytasz z raportu
  albo `hc read <nazwa>`. Po pracy `hc kill <nazwa>; hc rm <nazwa>`.
- Prośby roli o zgodę (status `blocked`): sam zatwierdzasz jednorazowo polecenia do odczytu
  (git do odczytu, `grep`) i kontrole z „Kontrole przed pushem” w GEMINI.md. `npm ci` i `pip install -r`
  tylko wtedy, gdy `git diff origin/main -- frontend/package*.json backend/requirements*.txt` jest pusty;
  `export_types` tylko z przekierowaniem do `../frontend/src/api-types.ts`. Push, `gh`, narzędzia
  HA, instalacja nowych pakietów, zapis poza worktree lub folderem raportów i wszystko inne: pytasz Darka.
- Role nie scalają PR, nie aktualizują dodatku i nie uruchamiają innych agentów. Ich uwagi oceniasz
  krytycznie, tak jak raporty `agy` i Copilota.
- Na tym laptopie backend nie startuje (Kontrola inteligentnych aplikacji blokuje bibliotekę `lxml`),
  więc zrzuty i e2e testera oraz budowniczego polegają na CI (artefakt `e2e-test-results`). Budowniczy
  pisze wtedy test i poprawkę bez zrzutu przed, strażnik oznacza pytest i e2e jako „NIE URUCHOMIONO
  (środowisko)” i nie daje PASS. O gotowości PR decyduje zielone CI, a o scaleniu Darek. Napisz to
  Darkowi wprost, nie udawaj lokalnego testu.
