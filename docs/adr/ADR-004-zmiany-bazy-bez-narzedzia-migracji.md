# ADR-004: Schemat bazy tylko rośnie, bez narzędzia do migracji

- Status: Proposed
- Date: 2026-12-27
- Area: `backend/app/database.py`, `backend/app/models.py`, `backend/app/services/backup.py`
- Decided by: właściciel aplikacji (do potwierdzenia); zapis stanu, który już działa

## Context

Baza jest jedna, na domowym serwerze, a aktualizacja dodatku ma działać bez obsługi. Przywrócona kopia może pochodzić ze starszej wersji.

## Decision

Przy starcie `init_db()` tworzy brakujące tabele i dodaje brakujące kolumny z listy `ADDED_COLUMNS`. To samo dzieje się po przywróceniu kopii. Kolumn i tabel nie usuwamy ani nie zmieniamy im typu.

## Rule

Nowa kolumna w istniejącej tabeli trafia do `models.py` i do `ADDED_COLUMNS`, z wartością domyślną albo NULL.

## Options

- Lista `ADDED_COLUMNS`: wygrała, bo to kilka linii bez nowej zależności, działa też dla starych kopii.
- Alembic: wymieniony w README na większą liczbę zmian. Wrócić do niego, gdy trzeba będzie zmienić typ kolumny, podzielić tabelę albo przepisać dane.

## Consequences

- Good: poprzednia wersja dodatku otwiera nowszą bazę, bo nadmiarowe kolumny jej nie przeszkadzają.
- Bad: testy startują z pustej bazy, więc nie wykryją brakującego wpisu ani złej definicji kolumny. Sprawdza to skrypt ze skilla `zmiana-bazy`.
- Bad: nieużywane kolumny zostają na zawsze.
