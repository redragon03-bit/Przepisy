"""0.33.2: serwer nie blokuje zapisów, miniatury od razu, właściwe gazetki, logowanie przed plikiem."""

import asyncio
import io
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import body_guard
from app.config import GROQ_VISION_MODEL
from app.database import SessionLocal, engine
from app.main import app, static_cache
from app.models import PromoLeaflet, Promotion, ShoppingItem
from app.services import ai, fetcher, images, importer, promotions, shopping
from app.services.ai import AiIngredient, AiRecipe, AiStep
from app.services.ingredients import split_different
from tests.test_ai import RESULT, _only
from tests.test_release_0190 import home_assistant  # noqa: F401 - fixture

TODAY = date.today()
HttpClient = httpx.Client  # prawdziwy, zanim testy go podmienią


def baza_wolna() -> bool:
    """Czy ktoś inny może teraz zapisywać do bazy (bez czekania na zwolnienie blokady)."""
    other = sqlite3.connect(engine.url.database, timeout=0)
    try:
        other.execute("BEGIN IMMEDIATE")
        other.rollback()
        return True
    except sqlite3.OperationalError:
        return False
    finally:
        other.close()


def zdjecie(size=(1200, 900)) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, "red").save(out, "JPEG")
    return out.getvalue()


# --- Baza nie czeka na internet ani na Home Assistanta ---

def test_import_nie_blokuje_bazy_przy_pobieraniu_zdjec(client, monkeypatch):
    html = (Path(__file__).parent / "recipe_page.html").read_text()
    wolna = []

    def pobierz(url):
        wolna.append(baza_wolna())
        return f"{len(wolna)}.jpg"

    def przepis(title):
        return AiRecipe(
            title=title, description="", servings="", prep_minutes=None, cook_minutes=None, total_minutes=None,
            original_language="pl",
            ingredients=[AiIngredient(text="mąka", name=f"mąka {title}", amount=None, unit="", original_text="")],
            steps=[AiStep(text="Wymieszaj.", image_index=1), AiStep(text="Usmaż.", image_index=0),
                   AiStep(text="Podaj.", image_index=None)],
            main_image_index=0, categories=[])

    monkeypatch.setattr(fetcher, "fetch_html", lambda url: (html, url))
    monkeypatch.setattr(importer.images, "download_image", pobierz)
    monkeypatch.setattr(importer.get_settings(), "anthropic_api_key", "test")
    monkeypatch.setattr(ai, "recipes_from_page", lambda page, categories: [przepis("Żurek"), przepis("Bigos")])
    job = client.post("/api/imports/url", json={"url": "https://example.com/pancakes"}).json()
    job = client.get(f"/api/imports/{job['id']}").json()
    assert job["status"] == "done", job["error"]
    assert wolna == [True] * 4  # dwa przepisy po dwa zdjęcia

    recipes = {r["title"]: client.get(f"/api/recipes/{r['id']}").json() for r in client.get("/api/recipes").json()}
    # Każdy przepis ma własne pliki, a zdjęcie główne nie powtarza się przy kroku
    assert [s["image_url"] for s in recipes["Żurek"]["steps"]] == ["/media/2.jpg", None, None]
    assert [s["image_url"] for s in recipes["Bigos"]["steps"]] == ["/media/4.jpg", None, None]


@pytest.fixture
def wolny_ha(home_assistant, monkeypatch):  # noqa: F811
    """HA, który przy każdym wywołaniu sprawdza, czy aplikacja nie trzyma w tym czasie bazy."""
    wolna = []
    real = home_assistant.handle

    def handle(request):
        wolna.append(baza_wolna())
        return real(request)

    monkeypatch.setattr(shopping.httpx, "Client",
                        lambda **kw: HttpClient(transport=httpx.MockTransport(handle), **kw))
    home_assistant.wolna = wolna
    return home_assistant


def dodaj_z_ha(client, *teksty):
    items = [client.post("/api/shopping", json={"text": t}).json() for t in teksty]
    client.post("/api/shopping/send-to-ha")
    return items


def test_zakupy_zapisane_zanim_odpowie_home_assistant(client, wolny_ha):
    mleko, chleb, _maslo = dodaj_z_ha(client, "mleko", "chleb", "masło")
    wolny_ha.wolna.clear()
    assert client.patch(f"/api/shopping/{mleko['id']}", json={"checked": True}).status_code == 200
    assert client.patch(f"/api/shopping/{chleb['id']}", json={"text": "bułki"}).status_code == 200
    assert client.delete(f"/api/shopping/{chleb['id']}").status_code == 204
    assert client.post("/api/shopping/clear").status_code == 204
    assert client.post("/api/shopping/clear?only_checked=false").status_code == 204
    assert len(wolny_ha.wolna) >= 5 and all(wolny_ha.wolna)
    assert wolny_ha.items == []


def test_zmiana_nazwy_bez_odpowiedzi_ha_pamieta_stary_wpis(client, home_assistant, monkeypatch):  # noqa: F811
    item, = dodaj_z_ha(client, "sok z cytryny")
    monkeypatch.setattr(shopping, "rename_in_home_assistant", lambda old, new: False)
    assert client.patch(f"/api/shopping/{item['id']}", json={"text": "sok z pomarańczy"}).json()["text"] == (
        "sok z pomarańczy")
    with SessionLocal() as db:
        assert db.get(ShoppingItem, item["id"]).ha_text == "sok z cytryny"


def test_zmiana_nazwy_nie_wskrzesza_pozycji_usunietej_w_trakcie(client, home_assistant, monkeypatch):  # noqa: F811
    item, = dodaj_z_ha(client, "chleb")

    def usuwa(old, new):
        with SessionLocal() as db:
            db.query(ShoppingItem).delete()
            db.commit()
        return True

    monkeypatch.setattr(shopping, "rename_in_home_assistant", usuwa)
    assert client.patch(f"/api/shopping/{item['id']}", json={"text": "bułki"}).status_code == 200
    assert client.get("/api/shopping").json() == []


@pytest.mark.parametrize("usun", [
    lambda client, item: client.delete(f"/api/shopping/{item['id']}"),
    lambda client, item: client.post("/api/shopping/clear?only_checked=false"),
], ids=["jedna", "cala-lista"])
def test_usunieta_nie_wraca_gdy_ktos_synchronizuje(client, home_assistant, monkeypatch, usun):  # noqa: F811
    item, = dodaj_z_ha(client, "mleko")
    real = shopping.update_in_home_assistant
    dopisane = []

    def w_trakcie(changes):
        if changes and not dopisane:
            dopisane.append(1)
            client.post("/api/shopping/sync")  # drugi telefon otwiera zakupy
            client.post("/api/shopping", json={"text": "chleb"})
        real(changes)

    monkeypatch.setattr(shopping, "update_in_home_assistant", w_trakcie)
    assert usun(client, item).status_code == 204
    assert [i["text"] for i in client.post("/api/shopping/sync").json()] == ["chleb"]
    assert home_assistant.items == []


def test_odznaczona_w_trakcie_usuwania_kupionych_zostaje(client, home_assistant, monkeypatch):  # noqa: F811
    mleko, chleb = dodaj_z_ha(client, "mleko", "chleb")
    for item in (mleko, chleb):
        client.patch(f"/api/shopping/{item['id']}", json={"checked": True})

    def w_trakcie(changes):
        with SessionLocal() as db:
            db.query(ShoppingItem).filter_by(id=mleko["id"]).update({"checked": False})
            db.commit()

    monkeypatch.setattr(shopping, "update_in_home_assistant", w_trakcie)
    assert client.post("/api/shopping/clear").status_code == 204
    assert [i["text"] for i in client.get("/api/shopping").json()] == ["mleko"]


def test_odhaczenie_i_nowa_nazwa_naraz(client, home_assistant):  # noqa: F811
    item, = dodaj_z_ha(client, "chleb")
    client.patch(f"/api/shopping/{item['id']}", json={"checked": True, "text": "bułki"})
    assert [(i["summary"], i["status"]) for i in home_assistant.items] == [("bułki", "completed")]


# --- Miniatury ---

def test_kilka_naraz_o_te_sama_miniature(client):
    nazwa = images.save_image_bytes(zdjecie((3000, 2000)))
    thumb = images.get_settings().thumbs_dir / nazwa
    for _ in range(4):
        thumb.unlink(missing_ok=True)
        with ThreadPoolExecutor(12) as pool:
            assert all(pool.map(lambda _n: images.thumbnail(nazwa), range(12)))
    assert Image.open(thumb).format == "JPEG"
    assert list(thumb.parent.glob("*.part")) == []


# --- Cukierki to nie cukier ---

def test_kupione_cukierki_nie_wpisuja_cukru(client):
    client.post("/api/recipes", json={"title": "Ciasto", "ingredients": [
        {"text": "cukier", "name": "cukier"}, {"text": "oliwa", "name": "oliwa"}]})
    for text in ("cukierki", "oliwki"):
        item = client.post("/api/shopping", json={"text": text}).json()
        client.patch(f"/api/shopping/{item['id']}", json={"checked": True})
    assert not {"cukier", "oliwa"} & set(client.get("/api/pantry").json())


@pytest.mark.parametrize("a, b", [
    ("fasola", "fasolka szparagowa"), ("śmietana kwaśna", "śmietanka 30%"), ("oliwa z oliwek", "oliwki zielone"),
    ("cukier", "cukierki"),
])
def test_ai_nie_laczy_podobnie_brzmiacych_produktow(a, b):
    assert split_different([a, b]) == []


# --- Mniejsze odpowiedzi i pamięć telefonu ---

def test_json_skompresowany_a_zdjecie_nie(client):
    for i in range(20):
        client.post("/api/shopping", json={"text": f"produkt numer {i}"})
    lista = client.get("/api/shopping")
    assert lista.headers["content-encoding"] == "gzip" and len(lista.json()) == 20
    assert "content-encoding" not in client.get("/api/shopping", headers={"Accept-Encoding": "identity"}).headers
    nazwa = images.save_image_bytes(zdjecie())
    foto = client.get(f"/media/{nazwa}")
    assert foto.status_code == 200 and "content-encoding" not in foto.headers


@pytest.mark.parametrize("path, na_stale", [
    ("assets/index-Ab12Cd34.js", True), ("index.html", False), ("sw.js", False), ("manifest.webmanifest", False),
])
def test_pamiec_plikow_aplikacji(path, na_stale):
    assert ("immutable" in static_cache(path)["Cache-Control"]) is na_stale
    assert (static_cache(path)["Cache-Control"] == "no-cache") is not na_stale


def test_ikona_pamietana_przez_dzien():
    assert static_cache("icon-512.png")["Cache-Control"] == "public, max-age=86400"


# --- Gazetki ---

DZIS = date(2026, 12, 20)
B, K = "Biedronka - gazetka promocyjna ", "Kaufland - gazetka promocyjna "


@pytest.mark.parametrize("title, start, end, name, main", [
    (K + "Gazetka Tygodnia od czwartku 17.12 do środy 23.12", (12, 17), (12, 23), "Gazetka Tygodnia", True),
    (K + "Mocny Start od poniedziałku 21.12 do środy 23.12", (12, 21), (12, 23), "Mocny Start", True),
    (B + "Od wtorku od wtorku 22.12 do środy 30.12", (12, 22), (12, 30), "Od wtorku", True),
    (B + "Od wtorku, Z ladą tradycyjną od wtorku 22.12 do środy 30.12", (12, 22), (12, 30),
     "Od wtorku, Z ladą tradycyjną", True),
    (B + "Od niedzieli od niedzieli 20.12 do środy 23.12", (12, 20), (12, 23), "Od niedzieli", True),
    ("Carrefour - gazetka promocyjna Gazetka Carrefour od poniedziałku od poniedziałku 21.12 do środy 23.12",
     (12, 21), (12, 23), "Gazetka Carrefour od poniedziałku", True),
    ("Od poniedziałku - 21.12-23.12", (12, 21), (12, 23), "Od poniedziałku", True),
    # Nie główne, choć przy dacie stoi dzień tygodnia
    (B + "Hity i inspiracje, od 12.12 od soboty 12.12 do soboty 02.01", (12, 12), (1, 2),
     "Hity i inspiracje, od 12.12", False),
    (B + "Zakupowe Inspiracje w Biedronce od wtorku 22.12", (12, 22), None, "Zakupowe Inspiracje w Biedronce", False),
    (B + "Biedronkowe oszczędności od środy od środy 16.12 do soboty 19.12", (12, 16), (12, 19),
     "Biedronkowe oszczędności od środy", False),
    (B + "Magiczna kraina zabawek od poniedziałku 02.11", (11, 2), None, "Magiczna kraina zabawek", False),
    (B + "Najlepsze oferty na piwo i alkohole od czwartku 17.12", (12, 17), None,
     "Najlepsze oferty na piwo i alkohole", False),
    (K + "Barek Kauflandu do środy 23.12", None, (12, 23), "Barek Kauflandu", False),
    (K + "Oferta Kaufland - Non Food od czwartku 17.12 do czwartku 31.12", (12, 17), (12, 31),
     "Oferta Kaufland - Non Food", False),
])
def test_tytuly_z_blixa(title, start, end, name, main):
    def dzien(md):
        return md and date(2027 if md[0] == 1 else 2026, *md)

    assert promotions.parse_dates(title, DZIS) == (dzien(start), dzien(end))
    assert promotions.leaflet_name(title) == name
    assert promotions.is_main(title) is main


def test_daty_z_naglowka_gazetki():
    # Pierwszy "zakres" to data z nazwy sklejona z początkiem ważności - gazetka wyglądała na zakończoną
    assert promotions.parse_dates("Hity i inspiracje, od 12.12 - 12.12-02.01 aktualna", DZIS) == (
        date(2026, 12, 12), date(2027, 1, 2))
    assert promotions.parse_dates("Od pon. 21.12 do śr. 23.12", DZIS) == (date(2026, 12, 21), date(2026, 12, 23))
    assert promotions.parse_dates("Hity od 12.12, katalog do środy 23.12", DZIS) == (
        date(2026, 12, 12), date(2026, 12, 23))
    assert promotions.parse_dates("Hity od 12.12, paczki do 1.5 kg", DZIS) == (date(2026, 12, 12), None)
    assert promotions.parse_dates("Od 10.99 zł do 20.12 zł", DZIS) == (None, None)


@pytest.mark.parametrize("name, skip", [
    ("Magiczna kraina zabawek", True), ("Najlepsze oferty na piwo i alkohole", True), ("Barek Kauflandu", True),
    ("Deszcz prezentów", True), ("Katalog dziecięcych marzeń", True), ("Żubrówka, Carlo Rossi", True),
    ("Oferta Kaufland: drogeria", False), ("Od wtorku", False), ("Hity i inspiracje", False),
])
def test_pomijane_gazetki(name, skip):
    assert promotions._skip(name, "") is skip


def gazetka(url, start=None, end=None, fetched=None, title="Od wtorku", store="Biedronka"):
    with SessionLocal() as db:
        leaflet = PromoLeaflet(store=store, title=title, url=url, valid_from=start, valid_to=end, status="done",
                               parser=promotions.PARSER_VERSION, fetched_at=fetched or datetime.now())
        leaflet.promotions.append(Promotion(name=url, ingredient="masło", price="2,49 zł", note=""))
        db.add(leaflet)
        db.commit()


def dni(n):
    return TODAY - timedelta(days=n)


def test_gazetki_bez_daty_konca_znikaja_po_14_dniach(client):
    gazetka("swieza", start=dni(14))
    gazetka("stara", start=dni(15))
    gazetka("bez dat", fetched=datetime.now() - timedelta(days=3))
    gazetka("bez dat, stara", fetched=datetime.now() - timedelta(days=16))
    gazetka("zakonczona", start=dni(9), end=dni(1))
    assert {p["name"] for p in client.get("/api/promotions").json()} == {"swieza", "bez dat"}
    assert len(client.get("/api/promotions/status").json()["leaflets"]) == 2


def test_zakonczona_gazetka_nie_jest_pobierana_od_nowa(client, monkeypatch):
    adres = "https://blix.pl/sklep/biedronka/gazetka/{}/"
    gazetka(adres.format(1), start=dni(9), end=dni(3))
    gazetka(adres.format(2), start=dni(60), end=dni(50))
    pobrane = []
    monkeypatch.setattr(promotions.get_settings(), "promo_stores", "biedronka")
    # Na liście sklepu bywa już bez dat, więc sama data jej nie odsieje
    monkeypatch.setattr(promotions, "_store_leaflets", lambda store: [
        promotions.Leaflet(store="Biedronka", title="Od wtorku", url=adres.format(1))])
    monkeypatch.setattr(promotions, "_read", lambda leaflet: pobrane.append(leaflet.url) or [])
    promotions.refresh()
    assert pobrane == []
    with SessionLocal() as db:
        zostala, = db.query(PromoLeaflet).all()
        assert zostala.url == adres.format(1) and zostala.promotions == []


def test_stare_wpisy_dostaja_daty_z_tytulu(client, monkeypatch):
    koniec = dni(-2)
    gazetka("trwa", fetched=datetime.now() - timedelta(days=5), title=f"Od wtorku do środy {koniec:%d.%m}")
    gazetka("koniec", fetched=datetime.now() - timedelta(days=5), title=f"Od wtorku do środy {dni(1):%d.%m}")
    monkeypatch.setattr(promotions, "configured_stores", lambda: [])
    promotions.refresh()
    assert [p["name"] for p in client.get("/api/promotions").json()] == ["trwa"]
    with SessionLocal() as db:
        assert db.query(PromoLeaflet).filter_by(url="trwa").one().valid_to == koniec


def test_glowna_gazetka_miesci_sie_w_limicie(client, monkeypatch):
    lista = [promotions.Leaflet(store="Kaufland", title=f"Inspiracje {i}", url=f"https://blix.pl/{i}")
             for i in range(promotions.MAX_NEW_LEAFLETS)]
    lista.append(promotions.Leaflet(store="Kaufland", title=K + "Gazetka Tygodnia", url="https://blix.pl/glowna"))
    czytane = []
    monkeypatch.setattr(promotions.get_settings(), "promo_stores", "kaufland")
    monkeypatch.setattr(promotions, "_store_leaflets", lambda store: lista)
    monkeypatch.setattr(promotions, "_read", lambda leaflet: czytane.append(leaflet.url) or [])
    promotions.refresh()
    assert czytane[0] == "https://blix.pl/glowna" and len(czytane) == promotions.MAX_NEW_LEAFLETS


# --- Zdjęcia tylko do modelu, który je widzi ---

def groq(monkeypatch, status=200):
    _only(monkeypatch, groq="q")
    sent = []

    def post(url, headers, json, timeout):
        sent.append(json)
        return SimpleNamespace(status_code=status, text="model_not_found" if status == 404 else "", headers={}, json=lambda: {
            "choices": [{"finish_reason": "stop", "message": {"content": RESULT.model_dump_json()}}]})

    monkeypatch.setattr(ai.openai_style.httpx, "post", post)
    return sent


def test_groq_wysyla_zdjecia_do_modelu_ktory_je_widzi(monkeypatch):
    sent = groq(monkeypatch)
    ai.recipes_from_images([b"jpeg"])
    ai.recipes_from_images([b"a", b"b", b"c"])
    ai.recipes_from_text("Placki: mąka, jajko.", [])
    assert [b["model"] == GROQ_VISION_MODEL for b in sent] == [True, True, False]
    assert sent[0]["reasoning_effort"] == "none"
    # 2 tys. tokenów na zdjęcie + odpowiedź mieszczą się w darmowych 8 tys. na minutę
    assert sent[0]["max_tokens"] <= 3000 and sent[1]["max_tokens"] <= 2000


def test_groq_nie_dostaje_wiecej_niz_3_zdjec(monkeypatch):
    sent = groq(monkeypatch)
    with pytest.raises(ai.AiError, match="najwyżej 3"):
        ai.recipes_from_images([b"x"] * 4)
    assert sent == []


@pytest.mark.parametrize("status, komunikat", [(402, "planu"), (404, "czytania zdjęć")])
def test_groq_czytelny_blad(monkeypatch, status, komunikat):
    groq(monkeypatch, status)
    with pytest.raises(ai.AiError, match=komunikat):
        ai.recipes_from_images([b"jpeg"])


# --- Logowanie i rozmiar, zanim serwer przyjmie plik ---

def wyslij(path, headers=(), chunks=()):
    """Zapytanie wprost do aplikacji: (kod, odpowiedź, ile kawałków treści serwer przeczytał)."""
    czekaja = [{"type": "http.request", "body": c, "more_body": True} for c in chunks]
    przeczytane, wyslane = [], []

    async def receive():
        if not czekaja:
            return {"type": "http.request", "body": b"", "more_body": False}
        przeczytane.append(1)
        return czekaja.pop(0)

    async def send(message):
        wyslane.append(message)

    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "POST", "scheme": "http",
             "path": path, "raw_path": path.encode(), "query_string": b"", "root_path": "",
             "headers": [(k.lower().encode(), v.encode()) for k, v in headers],
             "client": ("10.0.0.9", 1234), "server": ("test", 80)}
    asyncio.run(app(scope, receive, send))
    body = b"".join(m.get("body", b"") for m in wyslane)
    return wyslane[0]["status"], json.loads(body), len(przeczytane)


FORM = ("Content-Type", "multipart/form-data; boundary=x")
PLIK = b'--x\r\nContent-Disposition: form-data; name="files"; filename="a.jpg"\r\n\r\n'


@pytest.mark.parametrize("path", ["/api/imports/images", "/api/receipts", "/api/backup/restore",
                                  "/api/recipes/1/image", "/api/recipes/1/cooked"])
def test_bez_logowania_serwer_nie_czyta_pliku(client, path):
    kod, odpowiedz, przeczytane = wyslij(path, [FORM], [PLIK, b"x" * 1000])
    assert (kod, odpowiedz["detail"], przeczytane) == (401, "Zaloguj się", 0)


def test_kazdy_zapis_wymaga_logowania(client):
    """Nowa trasa bez logowania musi trafić na tę listę świadomie."""
    client.cookies.clear()
    bez_logowania = {
        path for path, methods in app.openapi()["paths"].items() for method in methods
        if method not in ("get", "head") and client.request(
            method, path.replace("{", "").replace("}", ""), content=b"").status_code != 401}
    assert bez_logowania == body_guard.PUBLIC


def test_domownik_nie_wysyla_kopii(client):
    client.post("/api/auth/accounts", json={"name": "Gość", "password": "haslo"})
    gosc = TestClient(app)
    assert gosc.post("/api/auth/login", json={"name": "Gość", "password": "haslo"}).status_code == 204
    ciastko = ("Cookie", f"session={gosc.cookies['session']}")
    kod, _odp, przeczytane = wyslij("/api/backup/restore", [FORM, ciastko], [PLIK])
    assert (kod, przeczytane) == (403, 0)


HASLO = ("X-App-Password", "tajne")


def test_za_duzy_plik_odrzucony_po_naglowku(client):
    kod, odpowiedz, przeczytane = wyslij("/api/receipts", [FORM, HASLO, ("Content-Length", str(10**9))], [PLIK])
    assert (kod, odpowiedz["detail"], przeczytane) == (413, body_guard.TOO_LARGE, 0)


@pytest.mark.parametrize("path, naglowek", [("/api/receipts", FORM), ("/api/shopping", ("Content-Type", "application/json"))])
def test_za_duzy_plik_w_kawalkach_przerwany(client, monkeypatch, path, naglowek):
    monkeypatch.setattr(body_guard, "body_limit", lambda _path: 5000)
    kod, odpowiedz, przeczytane = wyslij(path, [naglowek, HASLO], [PLIK] + [b"x" * 1000] * 50)
    assert (kod, odpowiedz["detail"]) == (413, body_guard.TOO_LARGE)
    assert przeczytane <= 7


def test_logowanie_przyjmuje_tylko_krotka_tresc(client):
    kod, _odp, przeczytane = wyslij("/api/auth/login", [("Content-Length", str(10**6))], [b"x"])
    assert (kod, przeczytane) == (413, 0)


def test_zle_haslo_w_naglowku_liczy_sie_raz(client):
    from app import auth

    wyslij("/api/shopping", [("X-App-Password", "zle")], [b"{}"])
    assert auth._failures["client:10.0.0.9"][0] == 1
