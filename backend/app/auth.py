"""Logowanie: właściciel hasłem z opcji dodatku, domownicy - nazwą i własnym hasłem.

Po zalogowaniu przeglądarka dostaje podpisane ciasteczko `session`.
Skróty iOS i inne skrypty mogą zamiast tego wysłać nagłówek
`X-App-Password: <hasło właściciela>`.

Właściciel (id None) widzi wszystko i zarządza kontami. Domownik (np. brat) ma wspólne
przepisy, ale własny plan, listę zakupów, spiżarnię, ulubione i oceny (services/kitchen.py),
zmienia tylko przepisy, które sam dodał, i nie ma dostępu do kopii zapasowych ani Home Assistant.
"""

import hashlib
import hmac
import ipaddress
import math
import secrets
import time
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request
from itsdangerous import BadSignature, URLSafeTimedSerializer

from .config import get_settings
from .database import SessionLocal

COOKIE_NAME = "session"
COOKIE_MAX_AGE = 365 * 24 * 3600  # rok - na telefonie nie chcemy logować się co chwilę


def _serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(get_settings().secret_key, salt="session")


def password_ok(password: str) -> bool:
    # compare_digest porównuje w stałym czasie (utrudnia zgadywanie hasła)
    return hmac.compare_digest(password.encode(), get_settings().app_password.encode())


def _password_tag() -> str:
    """Skrót hasła zapisany w ciasteczku: po zmianie hasła stare sesje przestają działać."""
    settings = get_settings()
    return hashlib.sha256(f"{settings.secret_key}:{settings.app_password}".encode()).hexdigest()[:16]


@dataclass(frozen=True)
class CurrentUser:
    """Zalogowana osoba. id None = właściciel aplikacji."""

    id: int | None
    name: str

    @property
    def is_owner(self) -> bool:
        return self.id is None


OWNER_NAME_KEY = "owner_name"
DEFAULT_OWNER_NAME = "Właściciel"
PBKDF2_ROUNDS = 200_000


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), PBKDF2_ROUNDS).hex()
    return f"{salt}${digest}"


def check_password(password: str, stored: str) -> bool:
    salt, _, digest = stored.partition("$")
    test = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), PBKDF2_ROUNDS).hex()
    return hmac.compare_digest(test, digest)


_owner_name: list[str] = []  # pamięć podręczna - nazwa jest potrzebna przy każdym zapytaniu


def owner_name() -> str:
    from .models import AppSetting

    if not _owner_name:
        with SessionLocal() as db:
            row = db.get(AppSetting, OWNER_NAME_KEY)
            _owner_name.append(row.value if row and row.value else DEFAULT_OWNER_NAME)
    return _owner_name[0]


def forget_owner_name() -> None:
    """Po zmianie nazwy w Ustawieniach (i w testach)."""
    _owner_name.clear()


def _member_tag(user_id: int, password_hash: str) -> str:
    """Jak _password_tag, ale dla domownika: zmiana jego hasła albo usunięcie konta kończy sesje."""
    secret = get_settings().secret_key
    return hashlib.sha256(f"{secret}:{user_id}:{password_hash}".encode()).hexdigest()[:16]


def make_session_token(user_id: int | None = None, password_hash: str = "") -> str:
    # Właściciel ma w ciasteczku sam skrót hasła - tak jak przed kontami, więc stare sesje działają
    if user_id is None:
        return _serializer().dumps(_password_tag())
    return _serializer().dumps({"u": user_id, "t": _member_tag(user_id, password_hash)})


def find_member(name: str):
    """Konto domownika o tej nazwie (bez względu na wielkość liter) albo None."""
    from .models import User

    wanted = name.strip().casefold()
    if not wanted:
        return None
    with SessionLocal() as db:
        return next((u for u in db.query(User) if u.name.casefold() == wanted), None)


# Ochrona przed zgadywaniem hasła: po MAX_FAILURES złych próbach z jednego adresu
# kolejne są odrzucane przez LOCK_SECONDS sekund.
MAX_FAILURES = 5
# Przez proxy (usługa Tailscale) wszyscy przychodzą z jednego adresu, a prawdziwy jest w
# X-Forwarded-For. Ten nagłówek da się podrobić, więc na cały adres proxy jest drugi,
# luźniejszy limit: zmienianie nagłówka nie daje nieskończenie wielu prób.
MAX_FAILURES_PER_PROXY = 30
LOCK_SECONDS = 60
_failures: dict[str, tuple[int, float]] = {}
# Skąd przychodzi proxy: ten sam komputer albo sieć kontenerów Home Assistanta (Supervisor).
# Telefon w domowej sieci czy w Tailscale łączy się wprost - jego nagłówkom nie ufamy.
TRUSTED_PROXIES = [ipaddress.ip_network(n) for n in ("127.0.0.0/8", "::1/128", "172.30.32.0/23")]


def _trusted_proxy(host: str) -> bool:
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    address = getattr(address, "ipv4_mapped", None) or address
    return any(address in network for network in TRUSTED_PROXIES)


def _forwarded(request: Request, header: str) -> str:
    """Ostatnia wartość nagłówka dopisanego przez proxy (wcześniejsze mógł wpisać klient)."""
    if not request.client or not _trusted_proxy(request.client.host):
        return ""
    values = ",".join(request.headers.getlist(header))
    return values.split(",")[-1].strip()


def via_https(request: Request) -> bool:
    """Telefon łączy się po https - wprost albo przez usługę Tailscale (proxy na http)."""
    return request.url.scheme == "https" or _forwarded(request, "x-forwarded-proto").lower() == "https"


def client_address(request: Request) -> str:
    """Klucz blokady: adres telefonu, a za proxy „adres-proxy>adres-telefonu”."""
    peer = request.client.host if request.client else "?"
    forwarded = _forwarded(request, "x-forwarded-for")
    return f"{peer}>{forwarded}" if forwarded else peer


def _limits(client: str) -> list[tuple[str, int]]:
    limits = [("client:" + client, MAX_FAILURES)]
    if ">" in client:
        limits.append(("proxy:" + client.split(">", 1)[0], MAX_FAILURES_PER_PROXY))
    return limits


def seconds_locked(client: str) -> int:
    """Ile sekund ten adres musi jeszcze poczekać z logowaniem (0 = może próbować)."""
    now = time.monotonic()
    waits = [0]
    for key, limit in _limits(client):
        count, until = _failures.get(key, (0, 0.0))
        if count >= limit:
            waits.append(max(0, math.ceil(until - now)))
    return max(waits)


def record_login(client: str, success: bool) -> None:
    if success:
        _failures.pop("client:" + client, None)
        return
    now = time.monotonic()
    if len(_failures) > 1000:  # nie trzymamy w pamięci starych adresów bez końca
        for old in [c for c, (_n, u) in _failures.items() if u < now]:
            del _failures[old]
    for key, _limit in _limits(client):
        count, until = _failures.get(key, (0, 0.0))
        # Złe próby liczymy od nowa, gdy od poprzedniej minęło LOCK_SECONDS
        count = 1 if now > until else count + 1
        _failures[key] = (count, now + LOCK_SECONDS)


# Konta domowników w pamięci na chwilę: bez tego każde zapytanie (także każda miniaturka
# na liście przepisów) otwierałoby bazę. Zmiana lub usunięcie konta czyści wpis od razu.
MEMBER_CACHE_SECONDS = 30
_members: dict[int, tuple[float, tuple[int, str, str] | None]] = {}
# Zwiększane przy każdej zmianie kont: odczyt z bazy sprzed zmiany nie trafi już do pamięci
_generation = [0]


def _member(user_id) -> tuple[int, str, str] | None:
    """(id, skrót hasła, nazwa) domownika albo None, gdy konta nie ma."""
    from .models import User

    if not isinstance(user_id, int):
        return None
    now = time.monotonic()
    cached = _members.get(user_id)
    if cached and cached[0] > now:
        return cached[1]
    generation = _generation[0]
    with SessionLocal() as db:
        user = db.get(User, user_id)
        member = (user.id, user.password_hash, user.name) if user else None
    if len(_members) > 100:
        _members.clear()
    if generation == _generation[0]:
        _members[user_id] = (now + MEMBER_CACHE_SECONDS, member)
    return member


def forget_members() -> None:
    """Po zmianie kont (hasło, nazwa, usunięcie, przywrócenie kopii) i w testach."""
    _generation[0] += 1
    _members.clear()


def user_from_request(request: Request) -> CurrentUser | None:
    """Kto jest zalogowany (None = nikt)."""
    if not get_settings().app_password:
        return CurrentUser(None, owner_name())  # hasło nie ustawione = wszyscy wpuszczeni jako właściciel
    header = request.headers.get("X-App-Password")
    if header is not None:
        # Hasło w nagłówku (Skróty iOS) ma ten sam limit złych prób co ekran logowania
        client = client_address(request)
        if seconds_locked(client):
            return None
        ok = password_ok(header)
        record_login(client, ok)
        return CurrentUser(None, owner_name()) if ok else None
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        return None
    try:
        data = _serializer().loads(token, max_age=COOKIE_MAX_AGE)
    except BadSignature:
        return None
    if isinstance(data, dict):
        member = _member(data.get("u"))
        if member is None or not hmac.compare_digest(str(data.get("t")), _member_tag(*member[:2])):
            return None
        return CurrentUser(member[0], member[2])
    if hmac.compare_digest(str(data), _password_tag()):
        return CurrentUser(None, owner_name())
    return None


def is_authenticated(request: Request) -> bool:
    return user_from_request(request) is not None


def current_user(request: Request) -> CurrentUser:
    """Zależność FastAPI: zalogowana osoba (401, gdy nikt)."""
    user = user_from_request(request)
    if user is None:
        raise HTTPException(status_code=401, detail="Zaloguj się")
    return user


def require_auth(user: CurrentUser = Depends(current_user)) -> None:
    """Zależność FastAPI: wpuszcza tylko zalogowanych."""


def require_owner(user: CurrentUser = Depends(current_user)) -> None:
    """Zależność FastAPI: tylko właściciel (kopie, Home Assistant, konta, ustawienia składników)."""
    if not user.is_owner:
        raise HTTPException(status_code=403, detail="To może zmienić tylko właściciel aplikacji")


def owned(column, user: CurrentUser):
    """Warunek SQL "należy do tej osoby" dla kolumny user_id (None = właściciel)."""
    return column.is_(None) if user.id is None else column == user.id
