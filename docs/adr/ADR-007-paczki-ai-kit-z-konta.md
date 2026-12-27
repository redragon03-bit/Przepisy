# ADR-007: Ogólne umiejętności agentów z paczek AI kit na koncie, wiedza o Przepisach w repo

- Status: Proposed
- Date: 2026-12-27
- Area: `.claude/`, `CLAUDE.md`
- Decided by: właściciel aplikacji (do potwierdzenia)

## Context

Repo ma własne role i skille, dopasowane do aplikacji i wydawania dodatku. AI kit daje ogólne: architekturę, testy, przeglądy, uczenie się z poprawek. Praca toczy się w chmurze i na laptopie.

## Decision

Paczki kitu są włączone na koncie claude.ai i stamtąd trafiają do każdej nowej sesji, także na laptop zalogowany na to konto. W repo nie ma ich kopii ani wpisu w `.claude/settings.json`. To, co dotyczy tylko Przepisów, jest w `.claude/skills/`, `.claude/agents/` i `docs/`.

## Rule

Gdy skill albo rola z repo i z paczki robią to samo, wygrywa ta z repo.

## Options

- Paczki na koncie: wygrały, bo działają w chmurze, skąd właściciel najczęściej pracuje.
- Wpis w `.claude/settings.json`: chmura go nie wczytuje, a na laptopie dałby każdą paczkę drugi raz.
- Skopiowanie skilli do repo: kopie by się starzały, a treść prywatnego kitu trafiłaby do publicznego repo.

## Consequences

- Good: jedna aktualizacja działa we wszystkich projektach.
- Bad: konto ładuje też paczki innych projektów (gry, .NET), co kosztuje trochę kontekstu w każdej sesji.
- Bad: paczki zmieniają się poza recenzją tego repo. Żadna nie daje zgody na push, scalenie ani zapis w HA.
- Bad: sesja na innym koncie nie ma paczek; zasady z repo muszą wystarczyć same.
