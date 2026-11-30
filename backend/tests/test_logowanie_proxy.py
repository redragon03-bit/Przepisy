"""Logowanie przez usługę Tailscale: proxy łączy się z aplikacją po http z adresu kontenera,
a adres telefonu i https podaje w nagłówkach X-Forwarded-*."""

import pytest
from fastapi.testclient import TestClient

from app import auth
from app.main import app

PROXY = ("172.30.32.1", 50000)


@pytest.fixture
def przez_proxy(client):
    """Klient, który przychodzi z adresu proxy (client tylko przygotowuje pustą bazę)."""
    auth._failures.clear()
    with TestClient(app, client=PROXY) as proxy:
        yield proxy


def zaloguj(klient, haslo, telefon=None, proto=None):
    naglowki = {}
    if telefon:
        naglowki["X-Forwarded-For"] = telefon
    if proto:
        naglowki["X-Forwarded-Proto"] = proto
    return klient.post("/api/auth/login", json={"password": haslo}, headers=naglowki)


def test_blokada_jednego_telefonu_nie_blokuje_drugiego(przez_proxy):
    for _ in range(auth.MAX_FAILURES):
        assert zaloguj(przez_proxy, "złe", "100.64.0.9").status_code == 401
    assert zaloguj(przez_proxy, "tajne", "100.64.0.9").status_code == 429
    # Darek na innym urządzeniu w sieci Tailscale dalej się loguje
    assert zaloguj(przez_proxy, "tajne", "100.64.0.2").status_code == 204


def test_podrobiony_naglowek_nie_daje_nieskonczenie_wielu_prob(przez_proxy):
    for numer in range(auth.MAX_FAILURES_PER_PROXY):
        assert zaloguj(przez_proxy, "złe", f"10.0.0.{numer}").status_code == 401
    assert zaloguj(przez_proxy, "tajne", "10.0.0.250").status_code == 429


def test_proxy_dopisuje_adres_na_koncu(przez_proxy):
    # Klient wpisał swój nagłówek, proxy dopisało prawdziwy adres - liczy się ostatni
    for numer in range(auth.MAX_FAILURES):
        assert zaloguj(przez_proxy, "złe", f"1.2.3.{numer}, 100.64.0.9").status_code == 401
    assert zaloguj(przez_proxy, "tajne", "100.64.0.9").status_code == 429


def test_naglowki_z_internetu_ignorowane():
    auth._failures.clear()
    with TestClient(app, client=("8.8.8.8", 1)) as obcy:
        for numer in range(auth.MAX_FAILURES):
            assert zaloguj(obcy, "złe", f"100.64.0.{numer}").status_code == 401
        assert zaloguj(obcy, "tajne", "100.64.0.99").status_code == 429


def test_ciasteczko_secure_za_proxy_https(przez_proxy):
    odpowiedz = zaloguj(przez_proxy, "tajne", "100.64.0.2", proto="https")
    assert odpowiedz.status_code == 204
    assert "secure" in odpowiedz.headers["set-cookie"].lower()


def test_ciasteczko_bez_secure_po_zwyklym_http(przez_proxy):
    # Stary adres http://…:8000 w domowej sieci (np. Skrót iOS) musi dalej działać
    odpowiedz = zaloguj(przez_proxy, "tajne")
    assert odpowiedz.status_code == 204
    assert "secure" not in odpowiedz.headers["set-cookie"].lower()


@pytest.mark.parametrize("adres", ["192.168.1.20", "100.64.0.7", "fd7a:115c:a1e0::5"])
def test_telefon_w_domu_albo_tailscale_nie_podrobi_naglowkow(adres):
    # Bezpośrednie połączenie z domowej sieci albo z Tailscale - to nie proxy
    auth._failures.clear()
    with TestClient(app, client=(adres, 1)) as telefon:
        for numer in range(auth.MAX_FAILURES):
            assert zaloguj(telefon, "złe", f"10.9.9.{numer}").status_code == 401
        assert zaloguj(telefon, "tajne", "10.9.9.99").status_code == 429
        auth._failures.clear()
        odpowiedz = zaloguj(telefon, "tajne", proto="https")
        assert odpowiedz.status_code == 204
        assert "secure" not in odpowiedz.headers["set-cookie"].lower()


def test_proxy_po_ipv6():
    auth._failures.clear()
    with TestClient(app, client=("::1", 1)) as proxy:
        for _ in range(auth.MAX_FAILURES):
            assert zaloguj(proxy, "złe", "100.64.0.9").status_code == 401
        assert zaloguj(proxy, "tajne", "100.64.0.2").status_code == 204


def test_gwiazdka_w_naglowku_nie_miesza_limitow(przez_proxy):
    for _ in range(auth.MAX_FAILURES):
        assert zaloguj(przez_proxy, "złe", "*").status_code == 401
    # Inne urządzenie za tym samym proxy liczy się osobno (limit całego proxy jest wyżej)
    assert zaloguj(przez_proxy, "tajne", "100.64.0.2").status_code == 204
