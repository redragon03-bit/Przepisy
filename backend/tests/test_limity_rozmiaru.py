"""Limity rozmiaru: pobierane strony i zdjęcia, przywracana kopia ZIP i wysyłane zdjęcia.

Za duży plik ma zostać odrzucony, zanim w całości trafi do pamięci albo na dysk dodatku.
"""

import gzip
import io
import zipfile

import httpx
import pytest

from app.routers import recipes as recipes_router
from app.services import backup, fetcher


@pytest.fixture
def strona(monkeypatch):
    """Pobieranie przez podstawiony serwer zamiast internetu; zwraca listę pobranych bajtów."""
    wyslane = []

    def serwer(request):
        if request.url.path == "/duza-bez-dlugosci":
            # Serwer nie podaje Content-Length - limit musi zadziałać w trakcie pobierania
            def kawalki():
                for _ in range(50):
                    wyslane.append(1000)
                    yield b"x" * 1000
            return httpx.Response(200, content=kawalki())
        if request.url.path == "/duza":
            return httpx.Response(200, content=b"x" * 5000)
        if request.url.path == "/zla-dlugosc":
            return httpx.Response(200, headers={"content-length": "abc"}, content=b"<p>ok</p>")
        if request.url.path == "/nie-ma":
            return httpx.Response(404, content=b"x" * 5000)
        return httpx.Response(200, headers={"content-type": "text/html; charset=utf-8",
                                            "content-encoding": "gzip"},
                              content=gzip.compress("<p>Żurek z jajkiem</p>".encode()))

    prawdziwy = httpx.Client

    class Klient(prawdziwy):
        def __init__(self, **kwargs):
            kwargs.pop("event_hooks", None)
            super().__init__(transport=httpx.MockTransport(serwer), **kwargs)

    monkeypatch.setattr(fetcher.httpx, "Client", Klient)
    monkeypatch.setattr(fetcher, "MAX_PAGE_BYTES", 2000)
    return wyslane


def test_strona_spakowana_gzip_z_polskimi_znakami(strona):
    html, adres = fetcher.fetch_html("https://przepisy.example/zurek")
    assert html == "<p>Żurek z jajkiem</p>"
    assert adres == "https://przepisy.example/zurek"


def test_za_duza_strona_z_naglowkiem_dlugosci(strona):
    with pytest.raises(fetcher.FetchError, match="za duży"):
        fetcher.fetch_html("https://przepisy.example/duza")


def test_za_duza_strona_przerwana_w_trakcie(strona):
    with pytest.raises(fetcher.FetchError, match="za duży"):
        fetcher.fetch_html("https://przepisy.example/duza-bez-dlugosci")
    # Pobieranie przerwane tuż po przekroczeniu limitu, nie po całym pliku
    assert sum(strona) <= 3000


def _zip_z_baza(rozmiar_bazy):
    plik = io.BytesIO()
    with zipfile.ZipFile(plik, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("przepisy.db", b"\0" * rozmiar_bazy)  # zera pakują się do kilkuset bajtów
    return plik.getvalue()


def test_bomba_zip_odrzucona_bez_zmiany_danych(client, monkeypatch):
    client.post("/api/recipes", json={"title": "Bigos", "ingredients": [], "steps": []})
    monkeypatch.setattr(backup, "MAX_RESTORE_BYTES", 10_000)
    kopia = _zip_z_baza(1_000_000)
    assert len(kopia) < 10_000  # sam plik mieści się w limicie, dopiero rozpakowany nie
    response = client.post("/api/backup/restore", files={"file": ("kopia.zip", kopia, "application/zip")})
    assert response.status_code == 400 and "za duża" in response.json()["detail"]
    assert [r["title"] for r in client.get("/api/recipes").json()] == ["Bigos"]


def test_za_duzy_plik_kopii(client, monkeypatch):
    monkeypatch.setattr(backup, "MAX_RESTORE_BYTES", 100)
    response = client.post("/api/backup/restore",
                           files={"file": ("kopia.zip", b"x" * 1000, "application/zip")})
    assert response.status_code == 413


def test_za_duze_zdjecie_przepisu(client, monkeypatch):
    recipe = client.post("/api/recipes", json={"title": "Pierogi", "ingredients": [], "steps": []}).json()
    monkeypatch.setattr(recipes_router, "MAX_IMAGE_UPLOAD_BYTES", 10)
    response = client.post(f"/api/recipes/{recipe['id']}/image",
                           files={"file": ("p.jpg", b"x" * 100, "image/jpeg")})
    assert response.status_code == 413


def test_zla_dlugosc_w_naglowku_nie_wywraca_pobierania(strona):
    html, _ = fetcher.fetch_html("https://przepisy.example/zla-dlugosc")
    assert html == "<p>ok</p>"


def test_duza_strona_bledu_daje_komunikat_o_bledzie(strona):
    with pytest.raises(fetcher.FetchError, match="błędem 404"):
        fetcher.fetch_html("https://przepisy.example/nie-ma")


def test_powtorzone_pliki_w_kopii_odrzucone(client):
    client.post("/api/recipes", json={"title": "Bigos", "ingredients": [], "steps": []})
    kopia = io.BytesIO()
    with zipfile.ZipFile(kopia, "w") as archive:
        archive.writestr("przepisy.db", b"x")
        for _ in range(3):
            archive.writestr("images/" + "a" * 32 + ".jpg", b"zdjecie")
    response = client.post("/api/backup/restore", files={"file": ("k.zip", kopia.getvalue(), "application/zip")})
    assert response.status_code == 400 and "powtórzone" in response.json()["detail"]
    assert [r["title"] for r in client.get("/api/recipes").json()] == ["Bigos"]


def test_uszkodzona_kopia_nie_zmienia_danych(client):
    client.post("/api/recipes", json={"title": "Sernik", "ingredients": [], "steps": []})
    dobra = client.get("/api/backup").content
    client.post("/api/recipes", json={"title": "Po kopii", "ingredients": [], "steps": []})
    # Psujemy bajt w środku spakowanej bazy - suma kontrolna się nie zgodzi
    zepsuta = bytearray(dobra)
    srodek = dobra.index(b"przepisy.db") + 200
    zepsuta[srodek] ^= 0xFF
    response = client.post("/api/backup/restore", files={"file": ("k.zip", bytes(zepsuta), "application/zip")})
    assert response.status_code == 400
    assert sorted(r["title"] for r in client.get("/api/recipes").json()) == ["Po kopii", "Sernik"]


def test_za_duze_zdjecie_przy_ugotowanym(client, monkeypatch):
    recipe = client.post("/api/recipes", json={"title": "Placki", "ingredients": [], "steps": []}).json()
    monkeypatch.setattr(recipes_router, "MAX_IMAGE_UPLOAD_BYTES", 10)
    response = client.post(f"/api/recipes/{recipe['id']}/cooked",
                           files={"photo": ("p.jpg", b"x" * 100, "image/jpeg")})
    assert response.status_code == 413
