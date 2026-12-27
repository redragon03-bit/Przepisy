---
paths:
  - "backend/app/**"
  - "testdata/**"
  - "frontend/src/lib/similar.ts"
  - "frontend/src/lib/scale.ts"
  - "frontend/src/lib/promo.ts"
---
# Zasady z ADR (powody: `docs/adr/`)

- Bez drugiego kontenera, osobnej bazy i płatnych usług; prace w tle to wątki tego samego procesu (ADR-001).
- AI tylko przez `services/ai`; gdy ktoś czeka, w `time_limit(CHAT_SECONDS)`, dłuższe w tle (ADR-002, skill `zmiana-ai`).
- Dane osoby przez `owned()`, spiżarnia i oceny przez `services/kitchen.py`; test z drugim kontem (ADR-003).
- Nowa kolumna: `models.py` i `ADDED_COLUMNS` (ADR-004, skill `zmiana-bazy`).
- Dopasowanie nazw, porcje i promocje: najpierw przypadek w `testdata/wspolne-przypadki.json`, potem Python i TypeScript (ADR-005).
