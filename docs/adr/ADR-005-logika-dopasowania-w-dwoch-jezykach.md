# ADR-005: Dopasowanie nazw i przeliczanie porcji są w Pythonie i TypeScripcie, pilnowane wspólnymi przypadkami

- Status: Proposed
- Date: 2026-12-27
- Area: `backend/app/services/{matching,ingredients,shopping,promotions}.py`, `frontend/src/lib/{similar,scale,promo}.ts`, `testdata/`
- Decided by: właściciel aplikacji (do potwierdzenia); zapis stanu, który już działa

## Context

Lista zakupów, „W domu” i przeliczanie porcji mają działać w telefonie bez zasięgu, a serwer potrzebuje tych samych reguł do planu, czatu i synchronizacji z HA. Poprawki w jednym miejscu rozjeżdżały się z drugim.

## Decision

Logika zostaje w obu językach. Oba zestawy testów czytają te same przypadki z `testdata/wspolne-przypadki.json`.

## Rule

Poprawkę dopasowania, porcji albo promocji zaczynasz od przypadku w `testdata/wspolne-przypadki.json` i robisz w obu językach.

## Options

- Wspólne przypadki testowe: wygrały jako najmniejszy koszt, a CI wykrywa rozjazd.
- Tylko serwer: telefon bez zasięgu nie pokazałby „brak” ani przeliczonych porcji.
- Jeden kod dla obu stron (np. WebAssembly): za trudne w utrzymaniu przy tej skali; ocena, nie zapis dawnej dyskusji.

## Consequences

- Good: rozjazd widać w testach, a nie na telefonie.
- Bad: każda poprawka to dwie zmiany.
- Bad: chronione jest tylko to, co ma przypadek w pliku.
