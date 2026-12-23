"""Plan na dziś w Home Assistant: czujnik sensor.przepisy_dzis ("Dziś na obiad: Gulasz").

Aplikacja sama ustawia stan czujnika przez API Home Assistant (POST /api/states/...),
więc w HA nie trzeba niczego konfigurować. Taki stan HA zapomina przy restarcie,
dlatego odświeżamy go co kwadrans (i od razu po każdej zmianie planu). Dzięki temu
czujnik zmienia się też sam o północy.

Przykłady użycia w HA: karta na dashboardzie w kuchni albo automatyzacja o 16:00
"Dziś na obiad: {{ states('sensor.przepisy_dzis') }}" z listą składników z atrybutu.

Drugi czujnik, sensor.przepisy_zakupy, to liczba pozycji do kupienia na liście właściciela,
z działami w atrybutach - np. pod powiadomienie "jesteś przy sklepie, kup: ...".
Wysyłamy go razem z planem i od razu po każdej zmianie listy zakupów.
"""

import logging
import threading
import time
from datetime import date, timedelta

import httpx
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import SessionLocal
from ..models import MealPlanEntry, ShoppingItem
from .aisles import aisle, aisle_order

log = logging.getLogger(__name__)

SENSOR = "sensor.przepisy_dzis"
SHOPPING_SENSOR = "sensor.przepisy_zakupy"
REFRESH_EVERY_SECONDS = 15 * 60
# Stan czujnika w HA może mieć najwyżej 255 znaków
MAX_STATE = 255


def _titles(db: Session, day: date) -> list[MealPlanEntry]:
    # Czujnik w HA pokazuje plan właściciela (domownicy mają własne plany)
    return db.query(MealPlanEntry).filter_by(day=day, user_id=None).order_by(MealPlanEntry.id).all()


def sensor_state(db: Session, today: date | None = None) -> dict:
    """Stan i atrybuty czujnika (bez wysyłania) - osobno, żeby dało się to przetestować."""
    today = today or date.today()
    entries = _titles(db, today)
    tomorrow = _titles(db, today + timedelta(days=1))
    state = ", ".join(e.recipe.title for e in entries) or "nic nie zaplanowano"
    return {
        "state": state[:MAX_STATE],
        "attributes": {
            "friendly_name": "Dziś na obiad",
            "icon": "mdi:silverware-fork-knife",
            "recipes": [
                {
                    "title": e.recipe.title,
                    "minutes": e.recipe.total_minutes,
                    "ingredients": [ri.text for ri in e.recipe.ingredients],
                    "path": f"/przepis/{e.recipe.id}",
                }
                for e in entries
            ],
            "tomorrow": ", ".join(e.recipe.title for e in tomorrow) or "nic nie zaplanowano",
        },
    }


def shopping_state(db: Session) -> dict:
    """Stan czujnika listy zakupów: liczba pozycji do kupienia, działy w kolejności sklepu."""
    items = (db.query(ShoppingItem).filter(ShoppingItem.user_id.is_(None), ShoppingItem.checked.is_(False))
             .order_by(ShoppingItem.id).all())
    order = {name: index for index, name in enumerate(aisle_order())}
    by_aisle: dict[str, list[str]] = {}
    for item in items:
        by_aisle.setdefault(aisle(item.name or item.text), []).append(item.text)
    aisles = dict(sorted(by_aisle.items(), key=lambda pair: order.get(pair[0], len(order))))
    return {
        "state": len(items),
        "attributes": {
            "friendly_name": "Do kupienia",
            "icon": "mdi:cart-outline",
            "unit_of_measurement": "poz.",
            "aisles": aisles,
            "items": [item.text for item in items],
        },
    }


def _post(url: str, token: str, sensor: str, body: dict, what: str) -> None:
    try:
        response = httpx.post(f"{url}/api/states/{sensor}", json=body, timeout=10,
                              headers={"Authorization": f"Bearer {token}"})
        if response.status_code >= 400:
            log.warning("Home Assistant nie przyjął %s: %s", what, response.status_code)
    except httpx.HTTPError as exc:
        log.warning("Nie udało się wysłać %s do Home Assistant: %s", what, exc)


def publish() -> None:
    """Wysyła plan na dziś i listę zakupów do Home Assistant. Błąd tylko zapisujemy w logu - to dodatek."""
    connection = get_settings().home_assistant
    if connection is None:
        return
    url, token = connection
    with SessionLocal() as db:
        plan, shopping = sensor_state(db), shopping_state(db)
    _post(url, token, SHOPPING_SENSOR, shopping, "listy zakupów")
    _post(url, token, SENSOR, plan, "planu na dziś")


# Jeden wątek w tle wysyła zmiany po kolei: przy szybkim odhaczaniu w sklepie starszy stan
# nie nadpisze nowszego, a kilka zmian naraz to jedno wysłanie
_pending = threading.Event()
_worker_lock = threading.Lock()
_worker: threading.Thread | None = None


def publish_in_background() -> None:
    """Po zmianie planu albo listy zakupów - bez czekania na HA w zapytaniu użytkownika."""
    global _worker
    if get_settings().home_assistant is None:
        return
    with _worker_lock:
        _pending.set()
        if _worker is None:
            _worker = threading.Thread(target=_drain, name="plan-sensor", daemon=True)
            _worker.start()


def _drain() -> None:
    global _worker
    while True:
        _pending.clear()
        try:
            publish()
        except Exception:
            log.exception("Plan na dziś i zakupy dla Home Assistant")
        with _worker_lock:
            if not _pending.is_set():
                _worker = None
                return


def _loop() -> None:
    while True:
        try:
            publish()
        except Exception:
            log.exception("Plan na dziś dla Home Assistant")
        time.sleep(REFRESH_EVERY_SECONDS)


def start_scheduler() -> None:
    if get_settings().home_assistant is not None:
        threading.Thread(target=_loop, name="plan-sensor-loop", daemon=True).start()
