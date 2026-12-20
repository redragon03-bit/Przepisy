"""0.31.2: paczka „bezpieczeństwo 2” - film z sieci domowej, nagłówki, gazetki domownika,
nowy adres kalendarza, pamięć kont domowników, opcje dodatku zgodne z config.py."""

import re
import socket
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import auth
from app.config import HA_OPTION_TO_ENV, HA_SSL_OPTIONS, Settings
from app.main import app
from app.services import fetcher, promotions, video

ADDON_CONFIG = Path(__file__).resolve().parents[2] / "ha-addon" / "config.yaml"


def _fake_dns(address: str):
    return lambda host, port, *args, **kwargs: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, 0))]


# --- yt-dlp nie dostaje adresu z sieci domowej ---


def test_video_link_to_home_network_is_refused(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", _fake_dns("192.168.1.10"))
    called = []
    monkeypatch.setattr(video.ytdlp_update, "module", lambda: called.append(1))
    with pytest.raises(fetcher.FetchError, match="sieci domowej"):
        video._extract_info("https://www.tiktok.com/@ktos/video/1")
    assert called == []  # yt-dlp nawet nie ruszył


def test_ensure_internet_host_allows_public_address(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", _fake_dns("142.250.0.1"))
    fetcher.ensure_internet_host("www.youtube.com")  # bez wyjątku


# --- nagłówki bezpieczeństwa ---


def test_security_headers(client):
    for path in ("/api/health", "/api/recipes"):
        response = client.get(path)
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["referrer-policy"] == "same-origin"
        assert response.headers["x-frame-options"] == "DENY"


# --- „Sprawdź gazetki” u domownika: najwyżej raz na godzinę ---


def _brother(client) -> TestClient:
    client.post("/api/auth/accounts", json={"name": "Naszman", "password": "brat123"})
    brother = TestClient(app)
    assert brother.post("/api/auth/login", json={"password": "brat123", "name": "Naszman"}).status_code == 204
    return brother


@pytest.fixture
def promo_ready(monkeypatch):
    monkeypatch.setattr(promotions, "configured_stores", lambda: ["lidl"])
    monkeypatch.setattr(promotions, "refresh_in_background", lambda: None)
    monkeypatch.setattr(promotions.status, "running", False)
    monkeypatch.setattr(promotions.status, "last_check", None)
    from app.services import ai

    monkeypatch.setattr(type(ai.get_settings()), "ai_enabled", property(lambda self: True))


def test_member_promo_refresh_has_cooldown(client, promo_ready, monkeypatch):
    brother = _brother(client)
    monkeypatch.setattr(promotions.status, "last_check", datetime.now() - timedelta(minutes=10))
    response = brother.post("/api/promotions/refresh")
    assert response.status_code == 429
    assert "min" in response.json()["detail"]
    # Właściciel może zawsze
    monkeypatch.setattr(promotions.status, "running", False)
    assert client.post("/api/promotions/refresh").status_code == 202


def test_member_promo_refresh_after_cooldown(client, promo_ready, monkeypatch):
    brother = _brother(client)
    monkeypatch.setattr(promotions.status, "last_check", datetime.now() - timedelta(hours=2))
    assert brother.post("/api/promotions/refresh").status_code == 202


# --- „zmień adres” kalendarza ---


def test_calendar_link_reset(client):
    old = client.get("/api/calendar/link").json()["path"]
    old_token = old.split("token=")[1]
    assert client.get("/api/calendar.ics", params={"token": old_token}).status_code == 200
    new = client.post("/api/calendar/link/reset").json()["path"]
    new_token = new.split("token=")[1]
    assert new_token != old_token
    assert client.get("/api/calendar/link").json()["path"] == new  # zapamiętany
    assert client.get("/api/calendar.ics", params={"token": old_token}).status_code == 404
    assert client.get("/api/calendar.ics", params={"token": new_token}).status_code == 200


def test_calendar_link_reset_owner_only(client):
    brother = _brother(client)
    assert brother.post("/api/calendar/link/reset").status_code == 403


# --- konta domowników w pamięci, ale zmiana konta działa od razu ---


def test_member_cache_skips_database(client, monkeypatch):
    brother = _brother(client)
    assert brother.get("/api/auth/status").status_code == 200
    opened = []
    real = auth.SessionLocal

    def counting_session():
        opened.append(1)
        return real()

    monkeypatch.setattr(auth, "SessionLocal", counting_session)
    assert brother.get("/api/recipes").status_code == 200
    assert opened == []  # konto z pamięci, bez otwierania bazy w auth


def test_deleted_member_is_logged_out_at_once(client):
    brother = _brother(client)
    assert brother.get("/api/recipes").status_code == 200
    member_id = next(a["id"] for a in client.get("/api/auth/accounts").json() if a["name"] == "Naszman")
    assert client.delete(f"/api/auth/accounts/{member_id}").status_code == 200
    assert brother.get("/api/recipes").status_code == 401


def test_member_password_change_by_owner_logs_out_at_once(client):
    brother = _brother(client)
    member_id = next(a["id"] for a in client.get("/api/auth/accounts").json() if a["name"] == "Naszman")
    assert client.patch(f"/api/auth/accounts/{member_id}", json={"password": "nowe-haslo"}).status_code == 200
    assert brother.get("/api/recipes").status_code == 401


# --- opcje dodatku zgodne z config.py ---


def _yaml_section(text: str, name: str) -> set[str]:
    """Klucze sekcji najwyższego poziomu (np. options:) - bez biblioteki YAML."""
    match = re.search(rf"^{name}:\n((?:[ \t]+.*\n?)+)", text, re.MULTILINE)
    assert match, name
    return {line.split(":", 1)[0].strip() for line in match.group(1).splitlines() if re.match(r"^  \w", line)}


def test_addon_options_match_config():
    text = ADDON_CONFIG.read_text(encoding="utf-8")
    options, schema = _yaml_section(text, "options"), _yaml_section(text, "schema")
    assert options == schema
    known = set(HA_OPTION_TO_ENV) | {option for option, _env, _default in HA_SSL_OPTIONS}
    assert options == known
    fields = set(Settings.model_fields)
    missing = [env for env in HA_OPTION_TO_ENV.values() if env.lower() not in fields]
    assert missing == []


def test_member_cache_skips_stale_read(client, monkeypatch):
    """Odczyt konta sprzed jego zmiany nie zostaje w pamięci."""
    _brother(client)
    member_id = next(a["id"] for a in client.get("/api/auth/accounts").json() if a["name"] == "Naszman")
    auth.forget_members()
    real = auth.SessionLocal

    def change_during_read():
        auth.forget_members()  # konto zmienione w trakcie odczytu
        return real()

    monkeypatch.setattr(auth, "SessionLocal", change_during_read)
    assert auth._member(member_id) is not None
    assert member_id not in auth._members


def test_calendar_bad_token_is_404(client):
    assert client.get("/api/calendar.ics", params={"token": "żółć"}).status_code == 404
