# ADR-001: Jedna aplikacja w jednym kontenerze, jako dodatek Home Assistant

- Status: Proposed
- Date: 2026-12-27
- Area: całość, `Dockerfile`, `ha-addon/`, `backend/app/main.py`
- Decided by: właściciel aplikacji (do potwierdzenia); zapis stanu, który już działa

## Context

Aplikacja jest dla jednego domu, ma nic nie kosztować i być czytelna dla początkującego programisty. Działa na domowym Home Assistant, a później ma się dać przenieść na serwer NAS.

## Decision

FastAPI serwuje API i zbudowany frontend React z jednego kontenera. Dane to jeden plik SQLite i folder zdjęć w `/data`. GitHub Actions buduje obraz, a dodatek HA pobiera go po numerze wersji. Telefon łączy się z portem aplikacji bezpośrednio albo przez usługę Tailscale z HTTPS, nie przez panel HA (ingress).

## Rule

Bez drugiego kontenera, osobnego serwera bazy, płatnego hostingu i ingress; prace w tle to wątki w tym samym procesie.

## Options

- Jeden kontener z SQLite: wygrał, bo jest darmowy, prosty i wchodzi do kopii zapasowych HA.
- Osobna baza (np. PostgreSQL) albo kolejka zadań: więcej części do pilnowania, bez korzyści przy kilku osobach.
- Panel HA (ingress): źle obsługuje wysyłanie plików i PWA (README, „Instalacja na Home Assistant”).
- HTTPS przez `serve` w dodatku Tailscale: Safari łączy się po IPv6 i strona się nie ładuje (README, „HTTPS”).

## Consequences

- Good: jedna rzecz do aktualizacji, jedna kopia zapasowa, ten sam obraz zadziała poza HA.
- Bad: restart dodatku przerywa prace w tle i kasuje stan z pamięci. Co ma przetrwać restart, musi być w bazie (tak zrobiono z minutnikami).
- Bad: SQLite ma jednego piszącego naraz. Zapis nie może czekać na internet ani na HA (poprawiane w 0.33.2).
