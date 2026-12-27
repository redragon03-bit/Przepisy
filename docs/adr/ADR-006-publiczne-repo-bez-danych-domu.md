# ADR-006: Repozytorium jest publiczne, dane domu są poza nim

- Status: Proposed
- Date: 2026-12-27
- Area: całe repozytorium, `.claude/`, `docs/`
- Decided by: właściciel aplikacji (do potwierdzenia); zapis stanu, który już działa

## Context

Home Assistant pobiera dodatek i obraz z GitHuba bez logowania. Ten sam kod opisuje jednak aplikację, która zna dom, konta i klucze.

## Decision

Kod, obraz, zasady agentów i dokumentacja są publiczne. Adresy, tokeny, nazwy usług powiadomień i reszta danych domu są w osobnym, prywatnym repozytorium albo w opcjach dodatku.

## Rule

Do plików, commitów i opisów PR nie wpisujesz adresów, tokenów, haseł ani danych domu; wskazujesz prywatne repozytorium.

## Options

- Publiczne repo z danymi domu gdzie indziej: wygrało, bo instalacja i aktualizacja dodatku działają bez tokenów.
- Prywatne repo i obraz: HA potrzebowałby danych logowania do rejestru obrazów.

## Consequences

- Good: prosta instalacja, a sekret nie ma powodu być w kodzie.
- Bad: pomyłka jest publiczna od razu i zostaje w historii. Pilnują tego hook strażnika i przegląd bezpieczeństwa, ale hook w chmurze bywa niepodłączony.
