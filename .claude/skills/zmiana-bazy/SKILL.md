---
name: zmiana-bazy
description: Zmiana bazy SQLite w aplikacji Przepisy - nowa kolumna, tabela albo indeks w backend/app/models.py, wartości domyślne, dane właściciela i domowników, kopie zapasowe oraz sprawdzenie na bazie z poprzedniej wersji. Używaj, zanim zmienisz models.py lub database.py.
---

# Zmiana bazy

Baza Darka jest jedna i prawdziwa, a `init_db()` zmienia ją sam przy starcie nowej wersji. Zmiana schematu wymaga „OK” Darka, zanim zaczniesz (`CLAUDE.md`, „Kto za co odpowiada”). Powody: `docs/adr/ADR-004-zmiany-bazy-bez-narzedzia-migracji.md`.

## Co gdzie wpisać

| Zmiana | `models.py` | `database.py` |
|---|---|---|
| Nowa tabela | klasa | nic, `create_all` ją utworzy |
| Nowa kolumna w istniejącej tabeli | pole | wpis w `ADDED_COLUMNS` |
| Nowy indeks w istniejącej tabeli | pole | `CREATE INDEX IF NOT EXISTS` w `init_db`; `create_all` pomija istniejące tabele |
| Nowe `unique` w istniejącej tabeli | pole | `CREATE UNIQUE INDEX IF NOT EXISTS` w `init_db`; padnie, gdy w bazie są już powtórzenia, więc najpierw je połącz |
| Zmiana typu, usunięcie, podział tabeli | nie rób | zatrzymaj się i zapytaj Darka: to nowy ADR |

Ograniczenia `ALTER TABLE ADD COLUMN` w SQLite:

- `NOT NULL` wymaga stałej wartości domyślnej innej niż NULL. `CURRENT_TIMESTAMP` nie przejdzie, więc data jest bez `NOT NULL`.
- Kolumna z `REFERENCES` musi mieć domyślnie NULL (mamy `foreign_keys=ON`).
- `UNIQUE` i `PRIMARY KEY` nie da się dodać.

Przy polu z wartością domyślną podaj w modelu także `server_default`, taki sam jak w `ADDED_COLUMNS`. Dzięki temu poprzednia wersja dodatku, która nie zna kolumny, nadal zapisze wiersz po cofnięciu aktualizacji.

## O czym łatwo zapomnieć

- **Dwie osoby.** Dane osobiste mają `user_id` (`NULL` = właściciel) z `ON DELETE CASCADE` i filtr `owned()`. Nowe pole w spiżarni, ocenach albo ulubionych potrzebuje pary: kolumna właściciela i tabela `Member*`, obie obsłużone w `services/kitchen.py`.
- **Łączenie składników.** Nowa tabela z `ingredient_id` musi być obsłużona w `merge_ingredients` (`services/ingredients.py`).
- **Kopia ZIP** zawiera tylko `przepisy.db` i `images/`. Nowy folder z plikami nie wejdzie do niej sam.
- **Uzupełnianie starych wierszy** w `init_db` uruchamia się przy każdym starcie i po przywróceniu kopii, więc musi dać ten sam wynik za drugim razem.
- Zmiana w `schemas.py` to nowe `frontend/src/api-types.ts` (skill `sprawdz-przed-pushem`).

## Sprawdzenie na starej bazie

`pytest` zaczyna od pustej bazy, więc **nie zauważy** brakującego wpisu w `ADDED_COLUMNS`. Uruchom z głównego folderu repo, Pythonem z zależnościami backendu:

```bash
git fetch origin main
python .claude/skills/zmiana-bazy/scripts/sprawdz_baze.py            # porównuje z origin/main
python .claude/skills/zmiana-bazy/scripts/sprawdz_baze.py c2ec115    # albo z innym scalonym commitem
```

Skrypt tworzy starym kodem bazę w folderze tymczasowym, z jednym wierszem w każdej tabeli, otwiera ją dwa razy nowym kodem i wypisuje brakujące kolumny, indeksy i ograniczenia unikalności. Kod wyjścia 1 oznacza, że aktualizacja zepsułaby bazę. Nie dotyka `backend/data`. Nie sprawdza przeliczania istniejących danych: na to napisz test w `backend/tests` ze starym wierszem.

W opisie PR napisz, co zmienia się w bazie i czy poprzednia wersja dodatku otworzy ją po cofnięciu.

Skrypt uruchamia kod z bieżącej gałęzi. Nie uruchamiaj go na nieprzejrzanej gałęzi z cudzego PR.
