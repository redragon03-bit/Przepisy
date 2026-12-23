"""Sprawdza logowanie i rozmiar zapytania, ZANIM serwer zacznie czytać jego treść.

FastAPI najpierw wczytuje całe ciało zapytania (pliki od razu na dysk), a dopiero potem pyta
zależności takie jak `require_auth`. Bez tej warstwy duży plik od kogoś niezalogowanego
trafiałby na dysk tylko po to, żeby zaraz go odrzucić.

Zależności w routerach zostają - to jest dodatkowe, wcześniejsze sito. Dokładne limity na jeden
plik (z komunikatem o konkretnym zdjęciu) dalej pilnują routery przez services/uploads.py.
Ścieżki porównujemy bez `root_path`, bo aplikacja działa zawsze pod głównym adresem (serve.py).
"""

import re

from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .auth import user_from_request
from .routers import imports, receipts, recipes
from .services import backup
from .services.receipts import MAX_PHOTOS

MB = 1024 * 1024
# Zapas ponad limit z routera: plik trochę za duży ma dostać dokładny komunikat routera
SPARE = 40 * MB
# Zwykłe zapytania (JSON): przepis, plan, lista zakupów, wklejony tekst
DEFAULT_LIMIT = 10 * MB
# Bez logowania: nazwa i hasło
PUBLIC_LIMIT = 64 * 1024
PUBLIC = {"/api/auth/login", "/api/auth/logout"}
OWNER_ONLY = {"/api/backup/restore"}

_RECIPE_PHOTO = re.compile(r"/api/recipes/\d+/(image|cooked)")


def body_limit(path: str) -> int:
    """Ile bajtów może mieć całe zapytanie pod tym adresem."""
    if path in PUBLIC:
        return PUBLIC_LIMIT
    if path == "/api/imports/images":
        return imports.MAX_FILES * imports.MAX_FILE_BYTES + SPARE
    if path == "/api/receipts":
        return MAX_PHOTOS * receipts.MAX_FILE_BYTES + SPARE
    if path == "/api/backup/restore":
        return backup.MAX_RESTORE_BYTES + SPARE
    if _RECIPE_PHOTO.fullmatch(path):
        return recipes.MAX_IMAGE_UPLOAD_BYTES + SPARE
    return DEFAULT_LIMIT


def _content_length(scope: Scope) -> int:
    try:
        return int(Headers(scope=scope).get("content-length", "0"))
    except ValueError:
        return 0  # rozmiar i tak liczymy przy czytaniu


async def _refusal(scope: Scope, limit: int) -> JSONResponse | None:
    path = scope["path"]
    if path not in PUBLIC:
        user = await run_in_threadpool(user_from_request, Request(scope))
        if user is None:
            return JSONResponse({"detail": "Zaloguj się"}, status_code=401)
        if path in OWNER_ONLY and not user.is_owner:
            return JSONResponse({"detail": "To może zmienić tylko właściciel aplikacji"}, status_code=403)
    if _content_length(scope) > limit:
        return JSONResponse({"detail": TOO_LARGE}, status_code=413)
    return None


TOO_LARGE = "To jest za duże, żeby wysłać - wybierz mniejszy plik."


class BodyGuard:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (scope["type"] != "http" or scope["method"] in ("GET", "HEAD", "OPTIONS")
                or not scope["path"].startswith("/api/")):
            await self.app(scope, receive, send)
            return
        limit = body_limit(scope["path"])
        refusal = await _refusal(scope, limit)
        if refusal is not None:
            await refusal(scope, receive, send)
            return
        received = 0

        async def limited() -> Message:
            # Content-Length bywa pusty (wysyłka w kawałkach), więc liczymy też to, co przyszło
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    raise HTTPException(413, TOO_LARGE)
            return message

        await self.app(scope, limited, send)
