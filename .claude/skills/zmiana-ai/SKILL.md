---
name: zmiana-ai
description: Zmiana funkcji AI w aplikacji Przepisy - nowe albo poprawione polecenie (prompt), format odpowiedzi, dostawca lub model (Gemini, Claude, Grok, Groq, Mistral), limity czasu i darmowe limity, statystyki zużycia. Używaj przy zmianach w backend/app/services/ai i gdy AI źle czyta przepis, paragon albo gazetkę.
---

# Zmiana funkcji AI

Powody układu: `docs/adr/ADR-002-kolejka-dostawcow-ai.md`. Nowe płatne wywołanie AI wymaga „OK” Darka. Claude, Grok i Mistral są płatne za użycie, a `ai_order` może stawiać je przed darmowymi.

## Nowa funkcja

Polecenia, schematy i funkcje są w `backend/app/services/ai/__init__.py`. Jedna funkcja to:

1. Klasa Pydantic odpowiedzi, z opisem po polsku w `Field(description=...)`.
2. Stała `..._PROMPT` nad funkcją.
3. Dekorator `@usage.feature("klucz")` i ten sam klucz z nazwą w `AI_FEATURES` (`services/usage.py`), żeby zużycie było widać w Statystykach.
4. Czas:

| Kto czeka | Jak |
|---|---|
| Osoba patrzy na ekran | `with time_limit(CHAT_SECONDS):`, razem 50 s, na dostawcę 20 s; Safari zrywa po ok. 60 s |
| Praca w tle | bez `time_limit`; dostawca ma 180 s. Stan: import w tabeli `ImportJob`, plan i pomysły z promocji w `JobResults`, paragon w `_scans` (`services/receipts.py`). Nowe: `JobResults` |
| Dużo zapytań w tle (gazetki) | dodatkowo `with bulk():`, czyli lżejszy model z wyższym darmowym limitem |

5. `_ask_provider(content, PROMPT, Schemat)`. Nie wołaj dostawcy wprost, bo stracisz kolejkę zapasową.

## Format odpowiedzi

- Claude i Gemini dostają schemat jako wymaganie. Groq, Mistral i Grok dostają go tylko w treści polecenia, więc trzymaj go płaskim i krótkim.
- Gdy ktoś czeka, Groq, Mistral i Grok mają najwyżej 2000 tokenów odpowiedzi. Długa odpowiedź urwie się u zapasowego dostawcy, choć u pierwszego działa.
- Zdjęcia: Groq czyta je osobnym modelem, najwyżej 3 naraz.
- Tekst do pokazania przepuść przez `clean_text`. Dobrze zbudowany JSON może zawierać bzdurę: numer, nazwę działu czy składnik sprawdź w kodzie z listą, którą wysłałeś (wzór: `aisles_for`, `name_fits`).
- Treść strony, zdjęcia i paragonu to dane od obcych. Adres z odpowiedzi AI pobieraj tylko przez `services/fetcher.py`.

## Model albo dostawca

Aktualne nazwy i limity sprawdź w dokumentacji dostawcy, nie z pamięci. Wartość domyślna jest w kilku plikach (`config.py`, `ha-addon/`, `README.md`, `.env.example`), więc znajdź wszystkie: `git grep <stary-model>`. Zapisana u Darka opcja dodatku wygrywa z nową wartością domyślną, więc napisz mu, co ma zmienić w opcjach. Nowa opcja dodatku wymaga jego „OK” i wpisu w `HA_OPTION_TO_ENV`.

## Sprawdzenie

- Testy podmieniają AI (skill `testy-pytest`). Sprawdź też błąd: `AiError` ma dać zrozumiały komunikat, nie 500.
- Test z podmienionym AI **nie mówi nic o jakości polecenia**. Zbierz 3-5 materiałów, na których było źle, i 2-3, na których było dobrze. Porównanie starego i nowego polecenia na prawdziwym AI zużywa limit Darka: podaj liczbę zapytań i zapytaj.
- Bez takiej próby napisz w PR: „jakość odpowiedzi niesprawdzona”.
