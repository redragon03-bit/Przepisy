"""Statystyki korzystania z aplikacji: kto, ile czasu, z jakich ekranów i ile AI.

Dane zostają w bazie na serwerze (tabele UsageActivity, UsageCount, AiUsage) i widzi je
tylko właściciel (GET /api/stats). Zapisujemy rzadko, żeby nie spowalniać aplikacji:
- czas: przy zapytaniu co najmniej minutę po poprzednim zapisie tej osoby dopisujemy
  czas od tamtego zapisu, a gdy przerwa była dłuższa niż IDLE_SECONDS - tylko minutę
  (osoba wróciła do aplikacji po przerwie);
- ekrany: telefon dołącza do zapytań nagłówek X-Ekran; jedno wejście na ekran liczymy
  najwyżej raz na VISIT_SECONDS;
- AI: każda odpowiedź albo błąd dostawcy (services/ai/_ask_provider).
"""

import contextvars
import logging
import queue
import threading
import time
from collections.abc import Callable
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from functools import wraps

from sqlalchemy.dialects.sqlite import insert

from ..database import SessionLocal
from ..models import AiUsage, UsageActivity, UsageCount

log = logging.getLogger(__name__)

OWNER = 0
BACKGROUND = -1
# Przerwa dłuższa niż to = osoba odłożyła telefon; nie liczymy jej jako korzystania
IDLE_SECONDS = 5 * 60
# Co ile najwyżej zapisujemy czas jednej osoby
WRITE_EVERY_SECONDS = 60
# Kolejne zapytania z tego samego ekranu w tym czasie to wciąż to samo wejście
VISIT_SECONDS = 30 * 60

# Ekrany aplikacji (nagłówek X-Ekran z frontend/src/api.ts) i ich nazwy w statystykach
SCREENS = {
    "przepisy": "Lista przepisów",
    "przepis": "Przepis",
    "gotowanie": "Tryb gotowania",
    "edycja": "Edycja przepisu",
    "dodaj": "Dodawanie przepisów",
    "czat": "Czat",
    "co-ugotowac": "Co ugotuję?",
    "promocje": "Promocje",
    "plan": "Plan posiłków",
    "zakupy": "Zakupy",
    "ustawienia": "Ustawienia",
    "pomoc": "Jak używać",
    "sekcje": "Sekcje przepisów",
}

# Do czego aplikacja pytała AI (dekorator feature w services/ai)
AI_FEATURES = {
    "import": "Import przepisów",
    "kategorie": "Kategorie",
    "zdjecia": "Szukanie zdjęć",
    "kalorie": "Kalorie",
    "czat": "Czat",
    "plan": "Plan tygodnia",
    "zamienniki": "Zamienniki",
    "warianty": "Warianty",
    "porzadki": "Podwójne składniki",
    "gazetki": "Czytanie gazetek",
    "pomysly": "Pomysły z promocji",
    "sekcje": "Sekcje przepisu",
    "paragon": "Paragon",
    "dzialy": "Działy w zakupach",
    "inne": "Inne",
}

# Kto teraz korzysta: ustawiane dla każdego zapytania (main.py). Zadania w tle uruchomione
# z zapytania (BackgroundTasks) dziedziczą tę wartość; wątki aplikacji mają BACKGROUND.
_account: contextvars.ContextVar[int] = contextvars.ContextVar("usage_account", default=BACKGROUND)
_feature: contextvars.ContextVar[str | None] = contextvars.ContextVar("usage_ai_feature", default=None)

_lock = threading.Lock()
# Ostatni zapis czasu każdej osoby (time.monotonic()) i ostatnie wejście na ekran
_last_write: dict[int, float] = {}
_last_visit: dict[tuple[int, str], float] = {}


def account_of(user_id: int | None) -> int:
    return OWNER if user_id is None else user_id


def set_account(account: int) -> contextvars.Token:
    return _account.set(account)


def reset_account(token: contextvars.Token) -> None:
    _account.reset(token)


def current_account() -> int:
    return _account.get()


def forget() -> None:
    """Czyści pamięć zapisów (testy)."""
    with _lock:
        _last_write.clear()
        _last_visit.clear()


def _upsert(db, model, keys: dict, values: dict, increments: dict) -> None:
    """Dodaje wiersz albo zwiększa liczniki istniejącego (jedno zapytanie SQLite)."""
    statement = insert(model).values(**keys, **values, **increments)
    update = {name: getattr(model, name) + statement.excluded[name] for name in increments}
    update.update({name: statement.excluded[name] for name in values})
    db.execute(statement.on_conflict_do_update(index_elements=list(keys), set_=update))


# Zapisy statystyk robi jeden wątek w tle: zapytanie użytkownika nigdy nie czeka na bazę
# (np. gdy inna sesja trzyma w tej chwili zapis SQLite)
_queue: queue.Queue[Callable[[], None]] = queue.Queue()
_worker: threading.Thread | None = None


def _work() -> None:
    while True:
        action = _queue.get()
        try:
            action()
        except Exception:  # noqa: BLE001 - błąd zapisu statystyk tylko do logu
            log.exception("Nie udało się zapisać statystyk")
        finally:
            _queue.task_done()


def _safe(action: Callable[[], None]) -> None:
    """Zleca zapis wątkowi w tle; statystyki nigdy nie mogą zepsuć tego, co użytkownik robi."""
    global _worker
    with _lock:
        if _worker is None or not _worker.is_alive():
            _worker = threading.Thread(target=_work, name="usage-stats", daemon=True)
            _worker.start()
    _queue.put(action)


def flush(timeout: float = 10) -> None:
    """Czeka (najwyżej `timeout` sekund), aż zlecone zapisy trafią do bazy (statystyki i testy)."""
    deadline = time.perf_counter() + timeout
    while _worker is not None and _worker.is_alive() and _queue.unfinished_tasks:
        if time.perf_counter() > deadline:
            log.warning("Statystyki: zapisy jeszcze czekają w kolejce")
            return
        time.sleep(0.02)


def record_request(account: int, screen: str | None) -> None:
    """Zapytanie od zalogowanej osoby: czas korzystania i wejście na ekran."""
    now = time.monotonic()
    seconds = 0
    visit = False
    with _lock:
        last = _last_write.get(account)
        if last is None or now - last >= WRITE_EVERY_SECONDS:
            seconds = int(now - last) if last is not None and now - last <= IDLE_SECONDS else WRITE_EVERY_SECONDS
            _last_write[account] = now
        if screen in SCREENS:
            seen = _last_visit.get((account, screen))
            if seen is None or now - seen >= VISIT_SECONDS:
                visit = True
            _last_visit[(account, screen)] = now
    if not seconds and not visit:
        return

    def write():
        today = date.today()
        with SessionLocal() as db:
            if seconds:
                _upsert(db, UsageActivity, {"account": account, "day": today},
                        {"last_seen": datetime.now()}, {"seconds": seconds})
            if visit:
                _upsert(db, UsageCount, {"account": account, "day": today, "key": f"ekran:{screen}"},
                        {}, {"count": 1})
            db.commit()

    _safe(write)


def count(key: str, amount: int = 1) -> None:
    """Licznik zdarzenia dla osoby z bieżącego zapytania, np. count("zakupy", 3)."""
    if amount <= 0:
        return
    account = current_account()

    def write():
        with SessionLocal() as db:
            _upsert(db, UsageCount, {"account": account, "day": date.today(), "key": key}, {}, {"count": amount})
            db.commit()

    _safe(write)


def feature(name: str):
    """Dekorator funkcji w services/ai: zapytania do AI w środku liczą się jako `name`.

    Liczy się funkcja najbardziej zewnętrzna (np. import, który sam prosi o kategorie).
    """

    def decorate(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            if _feature.get() is not None:
                return func(*args, **kwargs)
            token = _feature.set(name)
            try:
                return func(*args, **kwargs)
            finally:
                _feature.reset(token)

        return wrapper

    return decorate


class AiCall:
    """Zbiera dane jednej próby dostawcy AI: tokeny, trafienia na limit, który klucz odpowiedział."""

    def __init__(self, provider: str):
        self.provider = provider
        self.tokens_in = 0
        self.tokens_out = 0
        # Etykieta dostawcy, który odpowiedział (np. "Gemini (klucz 2)"), i limity na kluczach
        self.answered_by = provider
        self.rate_limited: dict[str, int] = {}


_call: contextvars.ContextVar[AiCall | None] = contextvars.ContextVar("usage_ai_call", default=None)


def note_tokens(tokens_in: int | None, tokens_out: int | None) -> None:
    """Dostawca AI podaje, ile tokenów zużyło zapytanie (o ile je zwraca)."""
    call = _call.get()
    if call is not None:
        call.tokens_in += tokens_in if isinstance(tokens_in, int) else 0
        call.tokens_out += tokens_out if isinstance(tokens_out, int) else 0


def note_rate_limit(label: str | None = None) -> None:
    """Dostawca (albo jego klucz `label`) odpowiedział 429 - wyczerpany limit."""
    call = _call.get()
    if call is not None:
        name = label or call.provider
        call.rate_limited[name] = call.rate_limited.get(name, 0) + 1


def note_answered_by(label: str) -> None:
    call = _call.get()
    if call is not None:
        call.answered_by = label


@contextmanager
def ai_call(provider: str):
    """Otacza jedną próbę dostawcy AI i zapisuje jej wynik do statystyk."""
    call = AiCall(provider)
    token = _call.set(call)
    ok = False
    try:
        yield call
        ok = True
    finally:
        _call.reset(token)
        _save_ai(call, ok)


def _save_ai(call: AiCall, ok: bool) -> None:
    account = current_account()
    feature_name = _feature.get() or "inne"
    rows: dict[str, dict] = {}
    main = rows.setdefault(call.answered_by, {"calls": 0, "failures": 0, "rate_limited": 0,
                                              "tokens_in": 0, "tokens_out": 0})
    main["calls" if ok else "failures"] += 1
    main["tokens_in"] += call.tokens_in
    main["tokens_out"] += call.tokens_out
    for label, hits in call.rate_limited.items():
        row = rows.setdefault(label, {"calls": 0, "failures": 0, "rate_limited": 0, "tokens_in": 0, "tokens_out": 0})
        row["rate_limited"] += hits

    def write():
        with SessionLocal() as db:
            for provider, numbers in rows.items():
                _upsert(db, AiUsage, {"account": account, "day": date.today(), "feature": feature_name,
                                      "provider": provider[:60]}, {}, numbers)
            db.commit()

    _safe(write)


def since(days: int) -> date | None:
    """Pierwszy dzień okresu: ostatnie `days` dni razem z dzisiejszym; 0 = całość."""
    return date.today() - timedelta(days=days - 1) if days > 0 else None
