"""Przepis z filmu: TikTok, YouTube, Instagram, Facebook.

Samego filmu nie oglądamy. Narzędzie yt-dlp pobiera tytuł, opis (autorzy często
wpisują tam cały przepis) i napisy, jeśli są. To wszystko trafia do AI jak tekst strony.
Instagram i Facebook często wymagają logowania - wtedy pokazujemy błąd z podpowiedzią.
"""

import logging
import re
from urllib.parse import parse_qs, urljoin, urlparse

from . import fetcher, ytdlp_update
from .scraper import PageContent

VIDEO_SITES = ("tiktok.com", "youtube.com", "youtu.be", "instagram.com", "facebook.com", "fb.watch")
# Napisy w tych językach, w tej kolejności (pl - ręczne albo automatyczne, potem oryginał filmu)
SUBTITLE_LANGUAGES = ("pl", "en")
MAX_SUBTITLE_CHARS = 20_000
MAX_SHARE_REDIRECTS = 5
# Jak przeglądarka na komputerze - z takimi nagłówkami rozwijał te linki sam yt-dlp
SHARE_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/140.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-us,en;q=0.5",
    "Sec-Fetch-Mode": "navigate",
}

log = logging.getLogger(__name__)


def is_video_url(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return any(host == site or host.endswith("." + site) for site in VIDEO_SITES)


def _is_share_link(url: str) -> bool:
    """Link z przycisku "Udostępnij" (facebook.com/share/r/..., fb.watch/...). Nie ma w nim numeru
    filmu, więc yt-dlp go nie zna. Krótkie linki TikToka i YouTube yt-dlp rozwija sam."""
    parts = urlparse(url)
    if not is_video_url(url):
        return False
    host = (parts.hostname or "").lower()
    return host.endswith("fb.watch") or (
        host.endswith(("facebook.com", "instagram.com")) and parts.path.startswith("/share/"))


def _skip_login_page(target: str) -> str:
    """Zamiast filmu bywa strona logowania - adres filmu jest wtedy w parametrze "next"."""
    parts = urlparse(target)
    if is_video_url(target) and parts.path.startswith(("/login", "/accounts/login")):
        after_login = parse_qs(parts.query).get("next", [""])[0]
        return urljoin(target, after_login) if after_login else ""
    return target


def resolve_share_link(url: str) -> str:
    """Link z "Udostępnij" -> właściwy adres filmu. Inne linki zwraca bez zmian.

    Idziemy po jednym przekierowaniu i tylko w obrębie serwisów z filmami, więc link
    nie zaprowadzi yt-dlp na obcą stronę ani do sieci domowej.
    """
    for _ in range(MAX_SHARE_REDIRECTS):
        if not _is_share_link(url):
            return url
        target = fetcher.redirect_target(url, SHARE_HEADERS)
        try:
            target = _skip_login_page(target or "")
            is_video = target.startswith("https://") and is_video_url(target)
        except ValueError:  # adres z błędem, np. "https://[x"
            is_video = False
        if not is_video:
            log.warning("Link %r nie prowadzi do filmu (przekierowanie: %r)", url, target)
            break
        url = target
    raise fetcher.FetchError(
        "Nie udało się otworzyć tego linku do filmu. Zrób screen opisu i zaimportuj zdjęcie.")


def _extract_info(url: str) -> dict:
    # yt-dlp ma własnego klienta HTTP, bez kontroli z fetcher.py - adres sprawdzamy sami
    fetcher.ensure_internet_host(urlparse(url).hostname or "")
    options = {"quiet": True, "no_warnings": True, "skip_download": True, "noplaylist": True,
               "socket_timeout": 20,
               # Bez ogólnego ekstraktora: przekierowanie z serwisu na obcą stronę nie zostanie pobrane
               "allowed_extractors": ["default", "-generic"]}
    # Najnowszy yt-dlp, jaki mamy - aplikacja pobiera go co tydzień (patrz ytdlp_update.py)
    with ytdlp_update.module().YoutubeDL(options) as ydl:
        return ydl.extract_info(url, download=False)


def _subtitle_url(info: dict) -> str | None:
    """Adres napisów w formacie VTT - najpierw ręczne, potem automatyczne."""
    languages = [*SUBTITLE_LANGUAGES, info.get("language") or ""]
    for source in ("subtitles", "automatic_captions"):
        tracks = info.get(source) or {}
        for lang in languages:
            for track in tracks.get(lang, []) if lang else []:
                if track.get("ext") == "vtt" and track.get("url"):
                    return track["url"]
    return None


_VTT_NOISE = re.compile(r"^(WEBVTT|Kind:|Language:|NOTE|\d+$|[\d:.]+ --> )")
_TAG = re.compile(r"<[^>]+>")


def vtt_to_text(vtt: str) -> str:
    """Napisy VTT -> zwykły tekst, bez znaczników czasu i powtórzeń (napisy automatyczne powtarzają linijki)."""
    lines: list[str] = []
    for line in vtt.splitlines():
        line = _TAG.sub("", line).strip()
        if line and not _VTT_NOISE.match(line) and (not lines or lines[-1] != line):
            lines.append(line)
    return " ".join(lines)


def _best_thumbnail(info: dict) -> str | None:
    """Największa miniatura filmu. yt-dlp w "thumbnail" daje zwykle dobrą, ale przy
    TikToku/Instagramie bywa to mała okładka - gdy znamy rozmiary, bierzemy największą."""
    sized = [t for t in info.get("thumbnails") or [] if t.get("url") and t.get("width") and t.get("height")]
    if sized:
        return max(sized, key=lambda t: t["width"] * t["height"])["url"]
    return info.get("thumbnail")


def read_video(url: str) -> PageContent:
    """Tytuł, opis i napisy filmu jako "strona" dla AI. Miniatura filmu to jedyny obrazek."""
    download_error = ytdlp_update.module().utils.DownloadError
    try:
        info = _extract_info(resolve_share_link(url))
    except download_error as exc:
        message = str(exc)
        if "login" in message.lower() or "cookies" in message.lower():
            raise fetcher.FetchError(
                "Ten film wymaga zalogowania. Zrób screen opisu przepisu i zaimportuj zdjęcie."
            ) from exc
        raise fetcher.FetchError("Nie udało się odczytać filmu. Zrób screen opisu i zaimportuj zdjęcie.") from exc
    parts = [f"Tytuł filmu: {info.get('title') or ''}", f"Autor: {info.get('uploader') or ''}",
             f"Opis filmu:\n{info.get('description') or '(brak)'}"]
    subtitles = _subtitle_url(info)
    if subtitles:
        try:
            text = vtt_to_text(fetcher.fetch_html(subtitles)[0])
            parts.append("Napisy (to, co mówi autor):\n" + text[:MAX_SUBTITLE_CHARS])
        except fetcher.FetchError:
            pass  # napisy to dodatek - opis zwykle wystarcza
    thumbnail = _best_thumbnail(info)
    return PageContent(url=url, recipe=None, text="\n\n".join(parts), image_urls=[thumbnail] if thumbnail else [])
