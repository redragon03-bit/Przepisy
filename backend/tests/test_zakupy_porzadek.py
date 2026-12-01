"""Lista zakupów porządkuje się sama: bez powtórzeń, a dopisane znowu znika z "Kupione"."""

from app.database import SessionLocal
from app.models import ShoppingItem
from app.services import shopping


def dodaj(client, text):
    response = client.post("/api/shopping", json={"text": text})
    assert response.status_code == 201, response.text
    return response.json()


def odhacz(client, item, checked=True):
    response = client.patch(f"/api/shopping/{item['id']}", json={"checked": checked})
    assert response.status_code == 200, response.text
    return response.json()


def lista(client):
    return [(i["text"], i["checked"]) for i in client.get("/api/shopping").json()]


def test_dopisane_znowu_znika_z_kupionych(client):
    odhacz(client, dodaj(client, "Pomelo żółte"))
    assert lista(client) == [("Pomelo żółte", True)]
    dodaj(client, "pomelo zolte")
    assert lista(client) == [("pomelo zolte", False)]


def test_podobna_nazwa_tez_zdejmuje_z_kupionych(client):
    odhacz(client, dodaj(client, "mleko"))
    dodaj(client, "2 l mleka")
    assert lista(client) == [("2 l mleka", False)]


def test_ten_sam_tekst_dwa_razy_do_kupienia(client):
    pierwsza = dodaj(client, "Pomelo żółte")
    druga = dodaj(client, "Pomelo  żółte")
    assert druga["id"] == pierwsza["id"]
    assert lista(client) == [("Pomelo żółte", False)]


def test_odhaczenie_jednej_z_podobnych_nie_kasuje_jej(client):
    mleko = dodaj(client, "mleko")
    dodaj(client, "2 l mleka")
    odhacz(client, mleko)
    assert sorted(lista(client)) == [("2 l mleka", False), ("mleko", True)]


def test_kupione_dwa_razy_zostaje_raz(client):
    odhacz(client, dodaj(client, "ser feta"))
    odhacz(client, dodaj(client, "Ser feta"))
    assert lista(client) == [("Ser feta", True)]


def test_odznaczenie_laczy_z_taka_sama_do_kupienia(client):
    stara = dodaj(client, "chleb")
    odhacz(client, stara)
    with SessionLocal() as db:  # stary zapis sprzed porządkowania: ta sama pozycja do kupienia
        db.add(ShoppingItem(text="chleb"))
        db.commit()
    zostala = odhacz(client, stara, checked=False)
    assert zostala["text"] == "chleb" and not zostala["checked"]
    assert lista(client) == [("chleb", False)]


def test_dopisane_w_home_assistant_znika_z_kupionych(client, monkeypatch):
    odhacz(client, dodaj(client, "Pomelo żółte"))

    def z_ha(db):  # w HA ktoś dopisał to samo
        db.add(ShoppingItem(text="pomelo żółte", ha_text="pomelo żółte"))

    monkeypatch.setattr(shopping, "sync_with_home_assistant", z_ha)
    assert client.post("/api/shopping/sync").status_code == 200
    assert lista(client) == [("pomelo żółte", False)]


def test_stare_powtorzenia_znikaja_przy_odczycie(client):
    with SessionLocal() as db:
        db.add_all([ShoppingItem(text="Pomelo żółte"), ShoppingItem(text="Pomelo żółte"),
                    ShoppingItem(text="Rurki waflowe", checked=True), ShoppingItem(text="rurki waflowe", checked=True)])
        db.commit()
    assert sorted(lista(client)) == [("Pomelo żółte", False), ("rurki waflowe", True)]


def test_powtorzenie_usuwane_tez_w_home_assistant(client, monkeypatch):
    zmiany = []
    monkeypatch.setattr(shopping, "update_in_home_assistant", lambda changes: zmiany.extend(changes))
    with SessionLocal() as db:
        db.add_all([ShoppingItem(text="Pomelo", ha_text="Pomelo"), ShoppingItem(text="Pomelo", ha_text="Pomelo"),
                    ShoppingItem(text="Mleko", ha_text="Mleko", checked=True),
                    ShoppingItem(text="mleko", ha_text="mleko")])
        db.commit()
    # Przy odczycie łączą się tylko powtórzenia; kupione zostaje (nie wiemy, co było pierwsze)
    assert sorted(lista(client)) == [("Mleko", True), ("Pomelo", False), ("mleko", False)]
    # Jedno z dwóch „Pomelo” znika też z listy w HA
    assert zmiany == [("Pomelo", "remove")]


def test_zdrobnienie_i_dopisek_to_inny_produkt(client):
    odhacz(client, dodaj(client, "oliwki"))
    odhacz(client, dodaj(client, "wino (białe)"))
    dodaj(client, "oliwa")
    dodaj(client, "wino (czerwone)")
    assert sorted(lista(client)) == [("oliwa", False), ("oliwki", True), ("wino (białe)", True),
                                     ("wino (czerwone)", False)]


def test_promocja_zdejmuje_z_kupionych(client, monkeypatch):
    from tests.test_release_090 import with_promos

    with_promos(client, monkeypatch)
    odhacz(client, dodaj(client, "masło"))
    maslo = next(p for p in client.get("/api/promotions").json() if p["ingredient"] == "masło")
    assert client.post(f"/api/promotions/{maslo['id']}/shopping").status_code == 201
    assert lista(client) == [("Masło ekstra Polmlek (Biedronka 2,49 zł)", False)]


def test_zmiana_nazwy_na_kupiony_produkt(client):
    odhacz(client, dodaj(client, "kefir"))
    jogurt = dodaj(client, "jogurt")
    assert client.patch(f"/api/shopping/{jogurt['id']}", json={"text": "Kefir"}).status_code == 200
    assert lista(client) == [("Kefir", False)]


def test_polaczona_przejmuje_wpis_w_ha_i_nazwe(client, monkeypatch):
    zmiany = []
    monkeypatch.setattr(shopping, "update_in_home_assistant", lambda changes: zmiany.extend(changes))
    with SessionLocal() as db:
        db.add_all([ShoppingItem(text="Pomelo"), ShoppingItem(text="pomelo", ha_text="pomelo", name="pomelo")])
        db.commit()
    assert lista(client) == [("Pomelo", False)]
    assert zmiany == []  # wpis w HA został - teraz należy do pozycji, która została
    with SessionLocal() as db:
        zostala = db.query(ShoppingItem).one()
        assert (zostala.ha_text, zostala.name) == ("pomelo", "pomelo")


def test_dopisane_drugi_raz_tez_zdejmuje_z_kupionych(client):
    # Na liście już było „mleko” do kupienia i „mleko” w Kupione; dopisane jeszcze raz
    with SessionLocal() as db:
        db.add_all([ShoppingItem(text="mleko", checked=True), ShoppingItem(text="mleko")])
        db.commit()
    dodaj(client, "mleko")
    assert lista(client) == [("mleko", False)]


def test_zmiana_nazwy_nie_rusza_innych_kupionych(client):
    jajka = dodaj(client, "jajka")
    dodaj(client, "2 l mleka")
    odhacz(client, dodaj(client, "mleko"))
    assert client.patch(f"/api/shopping/{jajka['id']}", json={"text": "jajka wiejskie"}).status_code == 200
    assert sorted(lista(client)) == [("2 l mleka", False), ("jajka wiejskie", False), ("mleko", True)]


def test_odhaczenie_starszej_podobnej_zostawia_odhaczona(client):
    mleko2l = dodaj(client, "2 l mleka")
    odhacz(client, dodaj(client, "mleko"))
    zostala = odhacz(client, mleko2l)
    assert zostala["id"] == mleko2l["id"] and zostala["checked"]
    assert lista(client) == [("2 l mleka", True)]


def test_ta_sama_promocja_dwa_razy(client, monkeypatch):
    from tests.test_release_090 import with_promos

    with_promos(client, monkeypatch)
    maslo = next(p for p in client.get("/api/promotions").json() if p["ingredient"] == "masło")
    pierwsza = client.post(f"/api/promotions/{maslo['id']}/shopping").json()
    druga = client.post(f"/api/promotions/{maslo['id']}/shopping").json()
    assert druga["id"] == pierwsza["id"]
    assert len(client.get("/api/shopping").json()) == 1
