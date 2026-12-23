"""Punkt wejścia aplikacji.

Uruchomienie lokalne:  uvicorn app.main:app --reload
Dokumentacja API:      http://localhost:8000/docs
"""

import logging
import re
import time
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from starlette.concurrency import run_in_threadpool
from starlette.middleware.gzip import GZipMiddleware

from .auth import require_auth, user_from_request
from .body_guard import BodyGuard
from .config import get_settings
from .database import init_db
from .routers import (
    appearance,
    auth,
    backup,
    calendar,
    categories,
    chat,
    imports,
    ingredients,
    pantry,
    plan,
    promotions,
    receipts,
    recipes,
    shopping,
    stats,
    timers,
)
from .services import backup as backup_service
from .services import images, plan_sensor, prep_reminder, timer_notify, usage, ytdlp_update
from .services import promotions as promotions_service
from .services.importer import remove_stale_uploads

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    remove_stale_uploads()
    timer_notify.restore()
    backup_service.start_scheduler()
    plan_sensor.start_scheduler()
    prep_reminder.start_scheduler()
    ytdlp_update.start_scheduler()
    promotions_service.start_scheduler()
    yield


app = FastAPI(title="Smocza strawa", lifespan=lifespan)
# Logowanie i rozmiar sprawdzamy, zanim serwer zacznie zapisywać wysyłany plik
app.add_middleware(BodyGuard)
# Lista promocji i kod aplikacji idą na telefon ok. 3 razy mniejsze. Zdjęć i ZIP-ów to nie rusza.
# Poziom 6: prawie tak małe jak przy 9, a dużo mniej pracy dla procesora
app.add_middleware(GZipMiddleware, minimum_size=1000, compresslevel=6)
# Zapytania wolniejsze niż to trafiają do logu dodatku - żeby przy „aplikacja wolno się
# wczytuje” było widać, czy czeka serwer, czy sieć (Tailscale / telefon)
SLOW_REQUEST_SECONDS = 1.0
log = logging.getLogger("przepisy.http")


@app.middleware("http")
async def log_slow_requests(request: Request, call_next):
    started = time.perf_counter()
    response = await call_next(request)
    elapsed = time.perf_counter() - started
    if elapsed >= SLOW_REQUEST_SECONDS and request.url.path.startswith("/api/"):
        log.warning(
            "Wolne zapytanie: %s %s - %.1f s (%d)", request.method, request.url.path, elapsed, response.status_code
        )
    return response


# Utwardzenie odpowiedzi: przeglądarka nie zgaduje typu pliku, nie wysyła adresu aplikacji do
# obcych stron (link do źródła przepisu) i nie pozwala osadzić aplikacji w ramce na cudzej stronie
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",
    "X-Frame-Options": "DENY",
}


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    for name, value in SECURITY_HEADERS.items():
        response.headers.setdefault(name, value)
    return response


def _usage_of(request: Request) -> int | None:
    """Kto wysłał zapytanie (do statystyk) - zapisuje czas i ekran; None = niezalogowany."""
    # Hasło w nagłówku (Skróty iOS, proxy HA) pomijamy: to nie korzystanie z aplikacji, a drugie
    # sprawdzenie hasła liczyłoby złe próby podwójnie (blokada logowania)
    if "x-app-password" in request.headers:
        return None
    user = user_from_request(request)
    if user is None:
        return None
    account = usage.account_of(user.id)
    usage.record_request(account, request.headers.get("x-ekran"))
    return account


@app.middleware("http")
async def track_usage(request: Request, call_next):
    """Statystyki korzystania (services/usage.py): czas w aplikacji, ekrany, AI na osobę."""
    path = request.url.path
    if not path.startswith("/api/") or path in ("/api/health", "/api/auth/login", "/api/auth/logout"):
        return await call_next(request)
    account = await run_in_threadpool(_usage_of, request)
    token = usage.set_account(usage.BACKGROUND if account is None else account)
    try:
        return await call_next(request)
    finally:
        usage.reset_account(token)


app.include_router(auth.router)
app.include_router(recipes.router)
app.include_router(ingredients.router)
app.include_router(categories.router)
app.include_router(shopping.router)
app.include_router(plan.router)
app.include_router(pantry.router)
app.include_router(chat.router)
app.include_router(imports.router)
app.include_router(backup.router)
app.include_router(timers.router)
app.include_router(calendar.router)
app.include_router(promotions.router)
app.include_router(appearance.router)
app.include_router(receipts.router)
app.include_router(stats.router)


@app.get("/api/health")
def health():
    return {"ok": True}


IMAGE_NAME = re.compile(r"[0-9a-f]{32}\.jpg")
# Nazwa pliku to losowy uuid - nowe zdjęcie ma nową nazwę, więc telefon może trzymać pliki bez końca
IMAGE_CACHE = {"Cache-Control": "private, max-age=31536000, immutable"}


@app.get("/media/thumb/{filename}", dependencies=[Depends(require_auth)])
def media_thumb(filename: str):
    """Miniatura zdjęcia przepisu (do list)."""
    path = images.thumbnail(filename) if IMAGE_NAME.fullmatch(filename) else None
    if path is None:
        raise HTTPException(404)
    return FileResponse(path, media_type="image/jpeg", headers=IMAGE_CACHE)


@app.get("/media/{filename}", dependencies=[Depends(require_auth)])
def media(filename: str):
    """Obrazki przepisów. Tylko dla zalogowanych."""
    # Nazwy plików tworzymy sami (uuid.jpg) - wszystko inne odrzucamy,
    # żeby nikt nie mógł odczytać pliku spoza folderu, np. "../przepisy.db"
    if not IMAGE_NAME.fullmatch(filename):
        raise HTTPException(404)
    path = get_settings().images_dir / filename
    if not path.exists():
        raise HTTPException(404)
    return FileResponse(path, headers=IMAGE_CACHE)


# Frontend (zbudowany React) serwujemy z tego samego serwera.
# Każdy adres, który nie jest API, dostaje index.html - routingiem zajmuje się React.
static_dir = get_settings().static_dir


def static_cache(path: str) -> dict[str, str]:
    """Jak długo telefon może trzymać plik aplikacji bez pytania serwera."""
    # Vite dopisuje do nazwy skrót treści (assets/index-Ab12Cd34.js): nowa wersja = nowa nazwa
    if path.startswith("assets/"):
        return {"Cache-Control": "public, max-age=31536000, immutable"}
    # Ikony zmieniają się rzadko, a ważą do 0,5 MB
    if path.endswith(".png"):
        return {"Cache-Control": "public, max-age=86400"}
    # index.html, sw.js, manifest: ta sama nazwa w każdej wersji, więc telefon zawsze pyta o świeże
    return {"Cache-Control": "no-cache"}


if static_dir and static_dir.exists():

    @app.get("/{path:path}", include_in_schema=False)
    def frontend(path: str):
        file = (static_dir / path).resolve()
        if path and file.is_file() and file.is_relative_to(static_dir.resolve()):
            return FileResponse(file, headers=static_cache(file.relative_to(static_dir.resolve()).as_posix()))
        if path.startswith("api/"):
            raise HTTPException(404)
        return FileResponse(static_dir / "index.html", headers={"Cache-Control": "no-cache"})
