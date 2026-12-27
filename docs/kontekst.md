# Kontekst dla agentów

Mapa tego, czego nie widać z jednego pliku. Funkcje i uruchamianie opisuje `README.md`, zasady pracy `CLAUDE.md`, powody decyzji `docs/adr/index.md`. Stan: 27.12.2026, wersja 0.33.3.

## Obszary

Backend jest podzielony na warstwy (`routers/`, `services/`), frontend na `pages/`, `components/`, `lib/`. Ta tabela zbiera, co należy do jednego obszaru.

| Obszar | Backend (`backend/app/`) | Frontend (`frontend/src/`) | Tabele |
|---|---|---|---|
| Przepisy | `routers/recipes.py`, `categories.py`; `services/images.py`, `image_search.py`, `schema_org.py` | `RecipesPage`, `RecipePage`, `EditRecipePage`, `CookingModePage`, `components/recipe/` | `Recipe`, `Step`, `RecipeIngredient`, `Category`, `CookLogEntry`, `MemberMark` |
| Import | `routers/imports.py`; `services/importer.py`, `fetcher.py`, `scraper.py`, `video.py` | `ImportPage` | `ImportJob` |
| Składniki i „Co ugotuję?” | `routers/ingredients.py`; `services/ingredients.py`, `matching.py` | `CookPage`, `lib/similar.ts` | `Ingredient` |
| Zakupy | `routers/shopping.py`; `services/shopping.py`, `aisles.py`, `aisle_guess.py` | `ShoppingPage`, `lib/shopping.ts`, `offlineShopping.ts` | `ShoppingItem`, `AisleGuess` |
| „W domu” i paragony | `routers/pantry.py`, `receipts.py`; `services/kitchen.py`, `receipts.py` | `PantryView`, `ReceiptSheet` | `Ingredient.in_pantry`, `MemberPantry`, `ReceiptAlias` |
| Plan | `routers/plan.py`, `calendar.py`; `services/calendar_feed.py`, `plan_sensor.py`, `prep_reminder.py` | `PlanPage`, `PlanDaySheet`, `PlanSuggestSheet` | `MealPlanEntry` |
| Promocje | `routers/promotions.py`; `services/promotions.py` | `PromotionsPage`, `lib/promo.ts` | `PromoLeaflet`, `PromoPage`, `Promotion`, `PromoFavorite`, `MemberPromoFavorite` |
| Czat | `routers/chat.py` | `ChatPage`, `lib/chatStore.ts` | brak |
| Konta, statystyki, kopie | `auth.py`, `routers/auth.py`, `stats.py`, `backup.py`; `services/usage.py`, `backup.py` | `SettingsPage`, `AccountsSection`, `StatsSheet`, `BackupSection` | `User`, `AppSetting`, `UsageActivity`, `UsageCount`, `AiUsage` |
| Minutniki | `routers/timers.py`; `services/timer_notify.py` | `lib/useTimers.tsx`, `TimersBar` | `ActiveTimer` |

## Zasady z ADR

Skrót opisuje obecny stan; powody i status są w `docs/adr/`. Dopóki zapis ma status `Proposed`, Darek może go zmienić, więc nie odmawiaj zmiany z jego powodu. Nowy albo zmieniony zapis zmienia też tę listę.

- **ADR-001:** jeden kontener i jeden proces; prace w tle to wątki.
- **ADR-002:** AI tylko przez `services/ai`; gdy użytkownik czeka, w `time_limit(CHAT_SECONDS)`.
- **ADR-003:** dane osoby przez `owned(...)`, spiżarnia i oceny przez `services/kitchen.py`.
- **ADR-004:** nowa kolumna w `models.py` i w `ADDED_COLUMNS` (skill `zmiana-bazy`).
- **ADR-005:** dopasowanie, porcje i promocje zmieniasz w Pythonie i TypeScripcie, zaczynając od `testdata/wspolne-przypadki.json`.
- **ADR-006:** żadnych adresów, tokenów ani danych domu w plikach, commitach i PR.
- **ADR-007:** gdy skill z repo i z paczki robią to samo, wygrywa ten z repo.

## Czego użyć, zanim napiszesz nowe

| Potrzeba | Jest w |
|---|---|
| Pobranie strony, obrazka lub JSON z internetu, z ochroną sieci domowej | `services/fetcher.py` |
| Plik od użytkownika z limitem rozmiaru | `services/uploads.py` (`read_limited`) |
| Wynik pracy AI w tle, prywatny dla osoby | `services/job_results.py` (`JobResults`) |
| Zapytanie do AI | `services/ai/__init__.py` (skill `zmiana-ai`) |
| Dane tej osoby | `auth.owned()`, `services/kitchen.py` |
| Porównanie tekstu bez ogonków i wielkości liter | `database.fold()`, dostępne też w SQL |
| Panel od dołu, przesuwanie wiersza | `components/Sheet.tsx`, `SwipeRow.tsx` |
| Komunikat z „Cofnij” | `lib/toast.tsx` |
| Dane na telefonie: duże / małe | `lib/offlineStore.ts` (IndexedDB) / `localStorage` |

## Granice ze światem

- **Home Assistant:** `Settings.home_assistant` daje adres i token. Usługi i encje pochodzą z opcji dodatku. Diagnoza: skill `diagnoza-ha`.
- **AI:** pięciu dostawców, kolejność z opcji `ai_order`. Claude, Grok i Mistral są płatne za użycie.
- **Gazetki:** strona Lidla i serwis Blix. Zmieniają się bez zapowiedzi (skill `gazetki-promocje`).
- **Telefon:** główny klient to PWA w Safari na iPhonie. Testy e2e działają w Chromium, więc błędu samego Safari nie potwierdzą.

## Prace w tle

Startują w `main.py` (`lifespan`): kopia co tydzień, czujniki planu i zakupów co 15 minut, przypomnienie o 20:00, aktualizacja `yt-dlp` co tydzień, gazetki co 12 godzin i nocne czytanie ich stron. Po restarcie minutniki wracają z bazy, a przerwany import dostaje status „nieudany”.

## Miejsca, które psują się najczęściej

Tematy, które wracają w `ha-addon/CHANGELOG.md` (wydania 0.9.0–0.33.3):

- dopasowanie nazw produktów: `similar.ts`, `matching.py`, `ingredients.py`; zasada w ADR-005,
- zakupy offline i kolejka zmian: `ShoppingPage.tsx`, `offlineShopping.ts`, `routers/shopping.py`,
- czytanie gazetek i wybór, które czytać: `services/promotions.py`.

## Sprawdzanie i działania na żywo

- Komplet kontroli: skill `sprawdz-przed-pushem`; te same uruchamia `.github/workflows/ci.yml`.
- Nie da się sprawdzić bez domu: prawdziwego Safari, Tailscale i odpowiedzi prawdziwego HA. Napisz to wprost.
- Scalenie, aktualizację dodatku i każdy zapis w HA zatwierdza Darek (`CLAUDE.md`, „Kto za co odpowiada”).
