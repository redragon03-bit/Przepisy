---
name: testy-pytest
description: Jak pisać testy pytest dla backendu Przepisy (FastAPI) - fixture client z conftest.py, podmiana AI i internetu przez monkeypatch, parametrize, tmp_path, testy błędów i logowania, plik test_release_<wersja>.py. Używaj przy każdej zmianie w backend/app, przy naprawie błędu (najpierw test, który go pokazuje) i przy przeglądzie pokrycia.
---

<!-- Adaptacja skilla python-testing z ECC (https://github.com/affaan-m/ecc), licencja MIT,
     (c) 2026 Affaan Mustafa. Pełny tekst licencji: .claude/skills/LICENCJA-ECC.md -->

# Testy backendu (pytest)

Kontrole przed pushem są w skillu `sprawdz-przed-pushem`; ten skill mówi, **jak** pisać testy.

## Zasada: najpierw test
1. **Czerwony:** test, który pokazuje błąd albo opisuje nowe zachowanie. Uruchom i zobacz,
   że pada z właściwego powodu (nie przez literówkę).
2. **Zielony:** najmniejsza zmiana w `backend/app`, po której przechodzi.
3. **Porządek:** popraw kod, testy dalej zielone.

Naprawa błędu bez testu, który go odtwarza, to tylko połowa roboty: błąd wróci.

## Gdzie i jak nazwać
- Nowa wersja dodatku: `backend/tests/test_release_<wersja bez kropek>.py`, np. `0.30.1` ->
  `test_release_0301.py`. Na górze docstring: `"""0.30.1: co Darek zobaczy."""`.
- Rozszerzenie istniejącej funkcji: dopisz do pliku, który już ją testuje
  (`grep -rln "<endpoint>" backend/tests`).
- Nazwy testów po polsku albo angielsku, ale opisowe: `test_marked_different_never_comes_back`,
  nie `test_1`.
- Pomocnicze funkcje bierz z istniejących testów, np. `from tests.test_api import make_recipe`.

## Fixture `client` (z `tests/conftest.py`)
- Każdy test dostaje **czystą bazę** w osobnym folderze danych i jest już zalogowany jako
  właściciel (`APP_PASSWORD=tajne`).
- Wyszukiwanie zdjęć jest wyłączone automatycznie (`no_image_search`, autouse).
- Nie twórz własnego `TestClient(app)` bez potrzeby; logowanie od zera testuj tak:
  ```python
  def test_bez_logowania_401(client):
      client.cookies.clear()
      assert client.get("/api/recipes").status_code == 401
  ```

## AI i internet: zawsze podmienione
Test nie może dzwonić do Gemini, Anthropic, stron z przepisami ani HA. Wzór z repo:
```python
from app.services import ai

def test_duplikaty(client, monkeypatch):
    monkeypatch.setattr(ai.get_settings(), "gemini_api_key", "test")   # AI "włączone"
    monkeypatch.setattr(ai, "find_duplicate_ingredients", lambda _: [["makaron", "mąka"]])
    ...
```
- Podmieniaj funkcję **tam, gdzie jest używana** (moduł, z którego router ją woła), nie tam,
  gdzie zdefiniowana, jeśli router zrobił `from ... import nazwa`.
- Pobieranie stron: podmień `app.services.fetcher` (np. `_get` albo funkcję wyżej), a stronę
  testową trzymaj w pliku obok (`tests/recipe_page.html`).
- Wywołania HA (`timer_notify`, `shopping`, `plan_sensor`): podmień funkcję wysyłającą i sprawdź,
  **co** by wysłała (lista wywołań w zmiennej), zamiast prawdziwego `httpx`.
- `monkeypatch.setattr` sam przywraca wartość po teście; nie używaj gołego `mock.patch` bez `with`.

## Parametryzacja (zamiast kopiowania testu)
```python
import pytest

@pytest.mark.parametrize("ilosc, oczekiwane", [
    ("1/2 szklanki", 0.5),
    ("2 łyżki", 2),
    ("", None),            # puste
    ("szczypta", None),    # bez liczby
], ids=["ulamek", "calkowita", "pusta", "bez-liczby"])
def test_ilosc(ilosc, oczekiwane):
    ...
```

## Przypadki brzegowe, o których łatwo zapomnieć
- polskie znaki i wielkość liter (`Żurek` vs `żurek`), spacje na końcu,
- puste listy i brak danych (pusty plan, pusta spiżarnia),
- bardzo długie teksty i limity rozmiaru (`test_limity_rozmiaru.py` jako wzór),
- daty: północ, zmiana czasu, strefa `Europe/Warsaw` vs UTC,
- powtórzenie tej samej akcji (podwójne kliknięcie = drugi POST): bez duplikatu, bez błędu,
- drugi użytkownik (konto domownika) nie widzi i nie zmienia danych właściciela (`owned()`),
- błąd z zewnątrz (AI rzuca wyjątek, HA zwraca 400/500): czytelny komunikat, kod 4xx/502, nie 500.

## Błędy i wyjątki
```python
def test_zly_link(client):
    r = client.post("/api/imports/url", json={"url": "ftp://x"})
    assert r.status_code == 400
    assert "http" in r.json()["detail"]
```
Dla funkcji bez HTTP: `with pytest.raises(FetchError, match="sieci domowej"):`.

## Pliki
`tmp_path` (fixture pytest) dla plików tymczasowych; nie pisz do `DATA_DIR` innych testów ani
do repo.

## Uruchamianie
```bash
cd backend
pytest -q                                   # całość (jak CI)
pytest -q tests/test_release_0301.py        # jeden plik
pytest -q -k duplikat                       # po nazwie
pytest -q --lf                              # tylko te, które ostatnio padły
pytest -q -x                                # stop na pierwszym błędzie
```
Pokrycie (`pytest-cov`) nie jest w `requirements-dev.txt` i nie dodajemy go przy okazji
(nowa zależność = osobna zgoda). Zamiast procentów: każda zmieniona ścieżka w `backend/app`
(w tym ścieżka błędu) ma test.

## Czego nie robić
- Nie wyłączaj, nie pomijaj (`skip`, `xfail`) i nie osłabiaj testu, żeby było zielono.
- Nie testuj szczegółów implementacji (prywatne zmienne), tylko zachowanie API.
- Nie wpisuj do testów prawdziwych adresów, tokenów ani danych domu (repo jest publiczne).
