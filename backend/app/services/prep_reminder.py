"""Przypomnienie dzień wcześniej: o 20:00 powiadomienie z Home Assistant, gdy przepis z planu
na jutro wymaga przygotowania wieczorem (namoczyć fasolę, zamarynować, rozmrozić mięso).

Idzie tą samą drogą co powiadomienia minutników (opcja ha_notify) i tylko z planu właściciela,
bo powiadomienia trafiają na jego telefon. Wyłącza się przełącznikiem w Ustawieniach → Informacje
(AppSetting "prep-reminder", domyślnie włączone). Data ostatniego wysłania jest w bazie, więc
restart dodatku po 20:00 nie wyśle przypomnienia drugi raz.
"""

import logging
import re
import threading
import time
from datetime import date, datetime, timedelta

from sqlalchemy.orm import Session

from ..database import SessionLocal
from ..models import AppSetting, MealPlanEntry
from . import timer_notify

log = logging.getLogger(__name__)

SETTING = "prep-reminder"
SENT = "prep-reminder:sent"
HOUR = 20
CHECK_EVERY_SECONDS = 5 * 60

# Kroki, które trzeba zacząć dzień wcześniej
# Tylko polecenia: "Dodaj ogórki marynowane", "Wsyp rozmrożony groszek" czy "Odstaw na 1 h do
# wyrośnięcia" nie wymagają niczego dzień wcześniej
_PREP = re.compile(
    r"\b(?:namocz|namocz(?:yć|ona|one|ony)|zamarynuj|marynuj|rozmroź|rozmrozić)\b|"
    r"\b(?:wyjmij|wyjąć) z zamrażarki\b|"
    r"\bprzez (?:całą )?noc\b|\bna (?:całą )?noc\b|\bodstaw(?:ić)? na (?:[6-9]|1\d|2[0-4])\s*(?:h|godz)",
    re.IGNORECASE,
)


def _setting(db: Session, key: str) -> str:
    row = db.get(AppSetting, key)
    return row.value if row else ""


def _set(db: Session, key: str, value: str) -> None:
    row = db.get(AppSetting, key)
    if row is None:
        db.add(AppSetting(key=key, value=value))
    else:
        row.value = value


def enabled(db: Session) -> bool:
    return _setting(db, SETTING) != "0"


def set_enabled(db: Session, on: bool) -> None:
    _set(db, SETTING, "1" if on else "0")


def _snippet(text: str) -> str:
    """Zdanie z krokiem przygotowania, skrócone do powiadomienia."""
    for sentence in re.split(r"(?<=[.!?])\s+", text.strip()):
        if _PREP.search(sentence):
            return sentence if len(sentence) <= 120 else sentence[:117].rstrip() + "…"
    return ""


def tips(db: Session, day: date) -> list[tuple[str, str]]:
    """[(tytuł przepisu, zdanie z krokiem)] dla planu właściciela na dany dzień."""
    entries = db.query(MealPlanEntry).filter_by(day=day, user_id=None).order_by(MealPlanEntry.id).all()
    found: list[tuple[str, str]] = []
    seen: set[int] = set()
    for entry in entries:
        recipe = entry.recipe
        if recipe.id in seen:
            continue
        seen.add(recipe.id)
        for step in recipe.steps:
            snippet = _snippet(step.text)
            if snippet:
                found.append((recipe.title, snippet))
                break
    return found


def message(found: list[tuple[str, str]]) -> str:
    return "\n".join(f"{title}: {snippet}" for title, snippet in found)


def check(now: datetime | None = None) -> bool:
    """Raz dziennie po 20:00: wysyła przypomnienie, jeśli jest o czym. Zwraca True po wysłaniu."""
    now = now or datetime.now()
    if now.hour < HOUR or not timer_notify.enabled():
        return False
    today = now.date().isoformat()
    with SessionLocal() as db:
        if _setting(db, SENT) == today or not enabled(db):
            return False
        # Do północy sprawdzamy co 5 minut - przepis dodany do planu o 21:00 też się liczy
        found = tips(db, now.date() + timedelta(days=1))
    # Zapamiętujemy dopiero po udanym wysłaniu - gdy HA akurat się restartuje, próba wróci za 5 minut
    if not found or not timer_notify.send("🥘 Na jutro przygotuj wieczorem", message(found), time_sensitive=False):
        return False
    with SessionLocal() as db:
        _set(db, SENT, today)
        db.commit()
    return True


def _loop() -> None:
    while True:
        try:
            check()
        except Exception:
            log.exception("Przypomnienie dzień wcześniej")
        time.sleep(CHECK_EVERY_SECONDS)


def start_scheduler() -> None:
    if timer_notify.enabled():
        threading.Thread(target=_loop, name="prep-reminder", daemon=True).start()
