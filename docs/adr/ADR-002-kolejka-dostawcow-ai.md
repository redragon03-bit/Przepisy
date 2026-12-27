# ADR-002: AI za wspólnym modułem, z kolejką zapasowych dostawców i limitem czasu

- Status: Proposed
- Date: 2026-12-27
- Area: `backend/app/services/ai/`, `backend/app/config.py`
- Decided by: właściciel aplikacji (do potwierdzenia); zapis stanu, który już działa

## Context

Darmowe limity AI się kończą, modele bywają przeciążone i wycofywane, a Safari zrywa zapytanie po około 60 sekundach. Aplikacja ma mimo to odpowiadać i nie generować kosztów bez wiedzy właściciela.

## Decision

Reszta aplikacji woła tylko funkcje z `services/ai/__init__.py`. Moduł pyta po kolei każdego dostawcę, do którego jest klucz, i sprawdza odpowiedź schematem Pydantic. Gdy ktoś czeka na ekranie, całość ma 50 s, a jeden dostawca 20 s. Dłuższe prace idą w tle.

## Rule

AI wołasz tylko przez `services/ai`; gdy użytkownik czeka, w `time_limit(CHAT_SECONDS)`, a dłuższą pracę puszczasz w tle.

## Options

- Własny moduł z kolejką dostawców: wygrał, bo wyczerpany limit jednego nie zatrzymuje aplikacji.
- Jeden dostawca: prościej, ale każda awaria i limit zatrzymuje import i czat.
- Zewnętrzna biblioteka albo bramka do wielu AI: nowa zależność lub usługa; nie ma zapisu, że była rozważana.

## Consequences

- Good: zmiana albo wycofanie modelu dotyka jednego pliku lub opcji dodatku.
- Bad: polecenie i schemat muszą działać u dostawców o różnej jakości, także tam, gdzie JSON nie jest wymuszony.
- Bad: nie ma zestawu przykładów do mierzenia jakości odpowiedzi. Pogorszenie po zmianie polecenia widać dopiero w użyciu.
