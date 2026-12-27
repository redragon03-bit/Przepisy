---
name: gazetki-promocje
description: Czytanie gazetek i promocje w aplikacji Przepisy (Lidl, Biedronka, Kaufland, Blix) - brak promocji, złe ceny, daty albo zdjęcia, zmiana strony sklepu, nowa sieć, nocny limit stron, dopasowanie promocji do składników. Używaj przy zmianach w backend/app/services/promotions.py i gdy na ekranie Promocje czegoś brakuje.
---

# Gazetki i promocje

Kod: `backend/app/services/promotions.py`, `routers/promotions.py`, `frontend/src/lib/promo.ts`.

## Droga danych

1. Co 12 h `refresh()` pobiera listy gazetek: Lidl ze swojej strony, reszta z Blixa.
2. Odpadają gazetki po terminie, z `SKIP_WORDS` w tytule lub adresie i już przeczytane. Zostaje do 8 nowych na sieć, główne najpierw.
3. AI wypisuje produkty z **tekstu** gazetki. Z Blixa trafiają tam tylko oferty z ceną.
4. Między 1:00 a 6:00 `read_pages()` czyta **obrazki** stron głównych gazetek z Blixa, do 150 stron na noc, na zmianę ze wszystkich gazetek. Stąd są zdjęcia i brakujące ceny.
5. `fits()` łączy promocję ze składnikiem, w aplikacji robi to `promo.ts`.

## Gdzie szukać przyczyny

| Objaw | Sprawdź |
|---|---|
| Brak całej sieci | błąd pobrania w logu; zmieniony HTML (`blix_leaflet_list`, `lidl_leaflets`); opcja `promo_stores` |
| Brak jednej gazetki | `_skip()` na jej tytule, `parse_dates()`, `expired()`, limit 8 |
| Produkty bez ceny lub zdjęcia | `is_main()` na tytule, `_without_twins()`, wyczerpany limit AI nocą |
| Zła cena | `priced_offers()`; Blix podaje „0,01 zł” jako zaślepkę (`MIN_PRICE`) |
| Zły rabat | `multi_buy_discount()`: „drugi 80% taniej” to 40% na sztukę |
| Promocja przy złym składniku | `name_fits()`, `details_fit()` i ich odpowiedniki w `promo.ts` |
| Ten sam produkt dwa razy | `same_product()`, `with_photo_twins()` |

Zacznij od logu dodatku (skill `diagnoza-ha`) i prawdziwego tytułu gazetki. Daty i nazwy w tytułach zmieniają się bez zapowiedzi i to one psuły się najczęściej.

## Zasady

- **`PARSER_VERSION`** podbijaj tylko wtedy, gdy stare gazetki trzeba przeczytać ponownie. To zużywa limit AI na wszystkie aktualne gazetki i kasuje ich zdjęcia oraz ceny z nocnego czytania. Same nie wrócą, bo strony zostają oznaczone jako przeczytane: razem z podbiciem wyczyść `leaflet.pages`. Gdy wystarczy poprawić zapisane wiersze, zrób to jak `_fill_dates()`.
- Przeczytana gazetka zostaje w bazie 30 dni po terminie, bez promocji. Bez tego wpisu byłaby pobierana od nowa.
- Limit Gemini jest wspólny z czatem i importem. Większe `PAGES_PER_NIGHT` albo częstsze sprawdzanie uzgodnij z Darkiem.
- Pobieramy na prywatny użytek, rzadko i tylko przez `services/fetcher.py`. Nie omijaj blokad stron.
- `refresh()` i `read_pages()` mają wspólną blokadę; błąd pobrania albo zepsuty obrazek jednej gazetki nie zatrzymuje pozostałych. `AiError` celowo kończy pracę, bo zwykle oznacza wyczerpany limit.

## Sprawdzenie

- Nowy tytuł gazetki dopisz do parametrów `test_tytuly_z_blixa` (`backend/tests/test_release_0332.py`): tytuł, daty, nazwa, czy główna.
- HTML w testach to mały wycinek w pliku testu, bez pobierania z sieci (wzór: `test_release_090.py`, `test_release_092.py`).
- Dopasowanie dopisz do `testdata/wspolne-przypadki.json`; sprawdzają je pytest i `npm test`.
- Nocne czytanie widać dopiero następnego dnia po aktualizacji. Napisz to Darkowi.
