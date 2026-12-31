"""Pobieranie stron i obrazków z internetu."""

import ipaddress
import logging
import socket
from urllib.parse import urljoin

import httpx

# Niektóre strony nie lubią "robotów", więc przedstawiamy się jak przeglądarka.
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 "
        "(KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
    ),
    "Accept-Language": "pl,en;q=0.8",
}
MAX_PAGE_BYTES = 8 * 1024 * 1024
MAX_IMAGE_BYTES = 15 * 1024 * 1024

log = logging.getLogger(__name__)


class FetchError(Exception):
    """Nie udało się pobrać strony - komunikat jest pokazywany użytkownikowi."""


def ensure_internet_host(host: str) -> None:
    """Rzuca FetchError, gdy nazwa wskazuje na sieć domową (router, Home Assistant, sam serwer)."""
    try:
        addresses = {info[4][0] for info in socket.getaddrinfo(host, None)}
    except (socket.gaierror, UnicodeError):
        return  # nie da się sprawdzić (np. serwer za proxy) - klient sam zgłosi błąd połączenia
    if any(not ipaddress.ip_address(a.split("%")[0]).is_global for a in addresses):
        raise FetchError("Ten link prowadzi do sieci domowej - aplikacja pobiera tylko strony z internetu.")


def _only_internet(request: httpx.Request) -> None:
    """Nie pobieramy niczego z sieci domowej.

    Sprawdzane przy każdym zapytaniu, także po przekierowaniu - strona w internecie
    mogłaby przekierować na adres w sieci domowej.
    """
    ensure_internet_host(request.url.host)


def _http_error(status: int) -> FetchError:
    return FetchError(
        f"Strona odpowiedziała błędem {status}. "
        "Może blokuje roboty albo wymaga logowania - spróbuj wrzucić screen."
    )


def _get(url: str, max_bytes: int) -> httpx.Response:
    if not url.startswith(("http://", "https://")):
        raise FetchError("Link musi zaczynać się od http:// albo https://")
    try:
        with httpx.Client(headers=HEADERS, follow_redirects=True, timeout=20,
                          event_hooks={"request": [_only_internet]}) as client:
            # Strumieniowo: za duży plik przerywamy w trakcie, zanim zajmie pamięć dodatku
            with client.stream("GET", url) as streamed:
                if streamed.status_code >= 400:
                    raise _http_error(streamed.status_code)
                try:
                    declared = int(streamed.headers.get("content-length") or 0)
                except ValueError:
                    declared = 0  # zła wartość - zostaje limit w trakcie pobierania
                if declared > max_bytes:
                    raise FetchError("Plik jest za duży")
                body = bytearray()
                for chunk in streamed.iter_bytes():
                    body.extend(chunk)
                    if len(body) > max_bytes:
                        raise FetchError("Plik jest za duży")
            # Treść jest już rozpakowana (gzip), więc bez nagłówków o kompresji i długości
            headers = [(k, v) for k, v in streamed.headers.multi_items()
                       if k.lower() not in ("content-encoding", "content-length")]
            response = httpx.Response(streamed.status_code, headers=headers,
                                      content=bytes(body), request=streamed.request)
    except httpx.HTTPError as exc:
        # Nazwa wyjątku (np. ProxyError) nic nie mówi użytkownikowi - szczegóły tylko do logu
        log.warning("Pobieranie %s nie powiodło się: %s: %s", url, exc.__class__.__name__, exc)
        raise FetchError("Strona nie odpowiada – spróbuj później.") from exc
    return response


def redirect_target(url: str, headers: dict[str, str]) -> str | None:
    """Dokąd przekierowuje strona - tylko jeden skok, bez pobierania treści. None = nie przekierowuje."""
    try:
        with (httpx.Client(headers=headers, follow_redirects=False, timeout=20,
                           event_hooks={"request": [_only_internet]}) as client,
              client.stream("GET", url) as response):
            location = response.headers.get("location")
            if response.is_redirect and location:
                return urljoin(url, location)
            log.info("Brak przekierowania z %r (odpowiedź %s)", url, response.status_code)
            return None
    except (httpx.HTTPError, httpx.InvalidURL, ValueError) as exc:
        log.warning("Sprawdzanie przekierowania %r nie powiodło się: %s: %s", url, exc.__class__.__name__, exc)
        raise FetchError("Strona nie odpowiada – spróbuj później.") from exc


def fetch_html(url: str) -> tuple[str, str]:
    """Zwraca (html, końcowy_url) - końcowy po przekierowaniach."""
    response = _get(url, MAX_PAGE_BYTES)
    return response.text, str(response.url)


def fetch_image(url: str) -> bytes:
    response = _get(url, MAX_IMAGE_BYTES)
    if not response.headers.get("content-type", "").startswith("image/"):
        raise FetchError("To nie jest obrazek")
    return response.content


def fetch_json(url: str) -> object:
    response = _get(url, MAX_PAGE_BYTES)
    try:
        return response.json()
    except ValueError as exc:
        raise FetchError("Strona nie zwróciła danych JSON") from exc
