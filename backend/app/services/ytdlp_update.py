"""Świeży yt-dlp bez przebudowy dodatku.

TikTok, YouTube i Instagram często zmieniają strony i wtedy stary yt-dlp przestaje
odczytywać filmy. Poprawki wychodzą co kilka dni, a obraz aplikacji budujemy tylko
przy nowej wersji. Dlatego raz w tygodniu aplikacja sama pobiera najnowszy yt-dlp
do folderu danych (data/pylib) i od następnego importu filmu używa właśnie jego.
Gdy pobranie się nie uda, zostaje wersja z obrazu - import działa jak wcześniej.
"""

import importlib
import logging
import re
import shutil
import subprocess
import sys
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType

import httpx

from ..config import get_settings

log = logging.getLogger(__name__)

UPDATE_EVERY_SECONDS = 7 * 24 * 3600
# Pierwsze sprawdzenie chwilę po starcie, żeby nie spowalniać uruchamiania
FIRST_CHECK_SECONDS = 10 * 60
PIP_TIMEOUT_SECONDS = 300
RETRY_AFTER_FAILURE_SECONDS = 24 * 3600
# Bierzemy najnowszą wersję, która jest na PyPI co najmniej tyle dni. Złośliwe wydanie
# (przejęte konto autora) zwykle zostaje wykryte i wycofane w ciągu godzin - zanim do nas trafi.
MIN_RELEASE_AGE = timedelta(days=3)
PYPI_URL = "https://pypi.org/pypi/yt-dlp/json"


def lib_dir() -> Path:
    return get_settings().data_dir / "pylib"


def _activate() -> None:
    """Folder z pobranym yt-dlp ma pierwszeństwo przed wersją z obrazu."""
    path = str(lib_dir())
    if lib_dir().exists() and path not in sys.path:
        sys.path.insert(0, path)


def module() -> ModuleType:
    """Moduł yt_dlp - najnowszy, jaki mamy (pobrany albo z obrazu)."""
    _activate()
    return importlib.import_module("yt_dlp")


def _due() -> bool:
    folder = lib_dir()
    return not folder.exists() or time.time() - folder.stat().st_mtime >= UPDATE_EVERY_SECONDS


def _version_key(version: str) -> tuple[int, ...] | None:
    """2026.11.23 -> (2026, 11, 23). Wersje testowe (a, b, rc, dev) i dziwne nazwy -> None."""
    parts = version.split(".")
    return tuple(int(p) for p in parts) if all(p.isdigit() for p in parts) else None


def _current_version() -> tuple[int, ...] | None:
    try:
        return _version_key(module().version.__version__)
    except Exception:  # brak modułu albo inny układ pakietu - zachowujemy się jak bez wersji
        return None


_SHA256 = re.compile(r"[0-9a-f]{64}")


def _pick_release(now: datetime | None = None) -> tuple[str, list[str]] | None:
    """Najnowsze wydanie starsze niż MIN_RELEASE_AGE: (wersja, skróty sha256 jego plików)."""
    now = now or datetime.now(UTC)
    try:
        response = httpx.get(PYPI_URL, timeout=30)
        response.raise_for_status()
        releases = response.json()["releases"]
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        log.warning("Nie udało się sprawdzić wersji yt-dlp na PyPI: %s", exc)
        return None
    candidates = []
    for version, files in releases.items():
        key = _version_key(version)
        try:
            if key is None or not files or any(f.get("yanked") for f in files):
                continue
            uploaded = max(datetime.fromisoformat(f["upload_time_iso_8601"].replace("Z", "+00:00"))
                           for f in files)
            hashes = [f["digests"]["sha256"] for f in files]
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
        if not all(isinstance(h, str) and _SHA256.fullmatch(h) for h in hashes):
            continue
        if now - uploaded >= MIN_RELEASE_AGE:
            candidates.append((key, version, hashes))
    if not candidates:
        return None
    _, version, hashes = max(candidates)
    return version, hashes


def update() -> bool:
    """Pobiera yt-dlp (najnowszy sprawdzony). True = jest nowa kopia (używana od następnego importu)."""
    folder = lib_dir()
    fresh = folder.with_name("pylib-new")
    shutil.rmtree(fresh, ignore_errors=True)
    release = _pick_release()
    if release is None:
        return False
    version, hashes = release
    current = _current_version()
    if current is not None and _version_key(version) <= current:
        # Obraz albo poprzednie pobranie ma już tę lub nowszą wersję - nie cofamy yt-dlp
        log.info("yt-dlp %s jest aktualny (sprawdzone wydanie: %s)", ".".join(map(str, current)), version)
        return False
    # Plik wymagań z wersją i skrótami: pip odrzuci plik inny niż ten, który PyPI podało wyżej
    requirements = folder.with_name("pylib-requirements.txt")
    try:
        requirements.write_text(
            f"yt-dlp=={version} " + " ".join(f"--hash=sha256:{h}" for h in hashes) + "\n",
            encoding="utf-8",
        )
        subprocess.run(
            [sys.executable, "-m", "pip", "install", "--quiet", "--no-cache-dir", "--no-deps",
             "--disable-pip-version-check", "--upgrade", "--require-hashes",
             "--target", str(fresh), "-r", str(requirements)],
            check=True, capture_output=True, timeout=PIP_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        log.warning("Nie udało się pobrać nowego yt-dlp (zostaje obecny): %s", exc)
        shutil.rmtree(fresh, ignore_errors=True)
        return False
    finally:
        requirements.unlink(missing_ok=True)
    shutil.rmtree(folder, ignore_errors=True)
    fresh.rename(folder)
    # Następny import yt_dlp wczyta pliki z nowego folderu
    for name in [n for n in sys.modules if n == "yt_dlp" or n.startswith("yt_dlp.")]:
        del sys.modules[name]
    importlib.invalidate_caches()
    log.info("Pobrano yt-dlp %s do %s", version, folder)
    return True


def _loop() -> None:
    time.sleep(FIRST_CHECK_SECONDS)
    while True:
        if _due() and not update():
            time.sleep(RETRY_AFTER_FAILURE_SECONDS)  # bez internetu nie próbujemy co godzinę
        time.sleep(3600)


def start_scheduler() -> None:
    if get_settings().ytdlp_auto_update:
        threading.Thread(target=_loop, name="ytdlp-update", daemon=True).start()
