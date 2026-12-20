"""Plan posiłków jako kalendarz .ics dla Home Assistant i innych kalendarzy.

Kalendarz pobiera plik sam, bez logowania, więc adres zawiera tajny token
(wyliczony z klucza aplikacji i hasła - zmiana hasła zmienia też adres). Właściciel
może też sam unieważnić adres w Ustawieniach („zmień adres”), bez zmiany hasła.
"""

import hashlib
import hmac
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from ..auth import _password_tag, require_owner
from ..config import get_settings
from ..database import get_db
from ..models import AppSetting, MealPlanEntry
from ..schemas import CalendarLink
from ..services import calendar_feed

router = APIRouter(prefix="/api", tags=["plan"])


# Losowa „sól” tokenu: pusta (do pierwszej zmiany) daje ten sam adres co przed 0.31.2,
# więc kalendarz w HA działa dalej po aktualizacji
SALT_KEY = "calendar:salt"


def _salt(db: Session) -> str:
    row = db.get(AppSetting, SALT_KEY)
    return row.value if row else ""


def calendar_token(db: Session) -> str:
    key = get_settings().secret_key.encode()
    salt = _salt(db)
    message = f"calendar:{_password_tag()}" + (f":{salt}" if salt else "")
    return hmac.new(key, message.encode(), hashlib.sha256).hexdigest()[:32]


def _link(db: Session) -> CalendarLink:
    return CalendarLink(path=f"/api/calendar.ics?token={calendar_token(db)}")


@router.get("/calendar/link", response_model=CalendarLink, dependencies=[Depends(require_owner)])
def calendar_link(db: Session = Depends(get_db)):
    """Ścieżka do kalendarza z tokenem - Ustawienia doklejają do niej adres aplikacji."""
    return _link(db)


@router.post("/calendar/link/reset", response_model=CalendarLink, dependencies=[Depends(require_owner)])
def reset_calendar_link(db: Session = Depends(get_db)):
    """Nowy token: stary adres kalendarza przestaje działać (np. gdy wyciekł)."""
    row = db.get(AppSetting, SALT_KEY)
    if row is None:
        row = AppSetting(key=SALT_KEY)
        db.add(row)
    row.value = secrets.token_hex(16)
    db.commit()
    return _link(db)


@router.get("/calendar.ics")
def calendar_ics(request: Request, token: str = "", app: str = "", db: Session = Depends(get_db)):
    """`app` = adres aplikacji do linków w wydarzeniach (HA pobiera plik z innego adresu niż telefon)."""
    if not hmac.compare_digest(token.encode(), calendar_token(db).encode()):
        raise HTTPException(404)
    start, end = calendar_feed.window()
    entries = (
        db.query(MealPlanEntry)
        .filter(MealPlanEntry.day.between(start, end), MealPlanEntry.user_id.is_(None))  # plan właściciela
        .order_by(MealPlanEntry.day, MealPlanEntry.id)
        .all()
    )
    base = app if app.startswith(("http://", "https://")) else str(request.base_url)
    body = calendar_feed.build(entries, base.rstrip("/"))
    return Response(body, media_type="text/calendar; charset=utf-8")
