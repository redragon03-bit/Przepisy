"""API minutników: serwer wysyła powiadomienie przez Home Assistant, gdy minutnik się skończy."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..auth import CurrentUser, current_user, require_auth, require_owner
from ..database import get_db
from ..schemas import PrepReminderIn, PrepReminderOut, TimerIn
from ..services import prep_reminder, timer_notify

router = APIRouter(prefix="/api/timers", tags=["minutniki"], dependencies=[Depends(require_auth)])


@router.post("", status_code=204)
def start_timer(data: TimerIn, user: CurrentUser = Depends(current_user)):
    """Minutnik wystartował na telefonie - o czasie przyjdzie powiadomienie (jeśli ustawiono ha_notify).

    Powiadomienia idą na telefon właściciela, więc minutniki domownika ich nie wysyłają.
    """
    if user.is_owner:
        timer_notify.start(data.id, data.label, data.seconds)


@router.delete("/{timer_id}", status_code=204)
def cancel_timer(timer_id: int, user: CurrentUser = Depends(current_user)):
    """Minutnik usunięty przed czasem - bez powiadomienia.

    Powiadomienia mają tylko minutniki właściciela, więc domownik nie ma czego anulować
    (i nie skasuje przypadkiem minutnika właściciela).
    """
    if user.is_owner:
        timer_notify.cancel(timer_id)


@router.get("/prep-reminder", response_model=PrepReminderOut, dependencies=[Depends(require_owner)])
def get_prep_reminder(db: Session = Depends(get_db)):
    """Przypomnienie o 20:00 o krokach na jutro (namoczyć, zamarynować) - tylko właściciel."""
    return PrepReminderOut(enabled=prep_reminder.enabled(db), available=timer_notify.enabled())


@router.put("/prep-reminder", response_model=PrepReminderOut, dependencies=[Depends(require_owner)])
def put_prep_reminder(data: PrepReminderIn, db: Session = Depends(get_db)):
    prep_reminder.set_enabled(db, data.enabled)
    db.commit()
    return PrepReminderOut(enabled=prep_reminder.enabled(db), available=timer_notify.enabled())
