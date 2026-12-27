# ADR-003: Właściciel to `user_id = NULL`, domownicy mają konta

- Status: Proposed
- Date: 2026-12-27
- Area: `backend/app/auth.py`, `backend/app/models.py`, `backend/app/services/kitchen.py`
- Decided by: właściciel aplikacji (do potwierdzenia); zapis stanu, który już działa

## Context

Aplikacja zaczęła jako jednoosobowa, z hasłem w opcjach dodatku. Konta domowników doszły w 0.11.0, a istniejące dane miały zostać bez przepisywania.

## Decision

Właściciel nie ma wiersza w `users`, a jego dane mają `user_id = NULL`. Domownik ma wiersz w `users`. Przepisy są wspólne; plan, zakupy, spiżarnia, ulubione i oceny są osobne. Spiżarnia, oceny i ulubione właściciela siedzą w kolumnach `Ingredient`, `Recipe` i w `PromoFavorite`, a domowników w tabelach `Member*`.

## Rule

Dane osoby filtrujesz przez `owned(Model.user_id, user)`, a spiżarnię i oceny czytasz i zmieniasz tylko przez `services/kitchen.py`.

## Options

- NULL dla właściciela: wygrał, bo stara baza działa bez migracji danych.
- Wiersz w `users` także dla właściciela: jeden sposób zapisu, ale wymagał przepisania wszystkich danych.
- Wspólna lista zakupów domowników: odrzucona, każdy ma osobną kuchnię z wyboru (`docs/sugestie-rozwoju.md`).

## Consequences

- Good: aktualizacja z wersji jednoosobowej niczego nie przenosiła.
- Bad: dwa miejsca na te same dane. Łatwo napisać kod działający tylko dla właściciela, dlatego potrzebny jest test z drugim kontem.
- Bad: puste hasło aplikacji oznacza, że każdy wchodzi jako właściciel.
