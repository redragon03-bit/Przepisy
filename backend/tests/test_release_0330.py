"""0.33.0: przypomnienie dzień wcześniej (o 20:00 przez HA) i czujnik sensor.przepisy_zakupy."""

import threading
import time
from datetime import date, datetime, timedelta

from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.main import app
from app.models import PromoLeaflet, Promotion
from app.services import plan_sensor, prep_reminder, timer_notify

# Prawdziwa funkcja (conftest podmienia ją w testach na nic nierobiącą)
REAL_PUBLISH_IN_BACKGROUND = plan_sensor.publish_in_background


def make_recipe(client, title, steps):
    body = {"title": title, "ingredients": [{"text": "fasola", "name": "fasola"}],
            "steps": [{"text": s} for s in steps]}
    return client.post("/api/recipes", json=body).json()


def plan(client, recipe, day):
    client.post("/api/plan", json={"day": day.isoformat(), "recipe_id": recipe["id"]})


def test_tips_find_steps_to_start_a_day_earlier(client):
    tomorrow = date.today() + timedelta(days=1)
    beans = make_recipe(client, "Fasolka po bretońsku", ["Fasolę namocz w zimnej wodzie na noc. Rano odcedź.", "Gotuj 1 h."])
    pork = make_recipe(client, "Karkówka", ["Mięso zamarynuj i odstaw do lodówki przez całą noc."])
    soup = make_recipe(client, "Zupa pomidorowa", ["Gotuj 20 minut."])
    for recipe in (beans, pork, soup):
        plan(client, recipe, tomorrow)
    with SessionLocal() as db:
        found = prep_reminder.tips(db, tomorrow)
    assert found == [
        ("Fasolka po bretońsku", "Fasolę namocz w zimnej wodzie na noc."),
        ("Karkówka", "Mięso zamarynuj i odstaw do lodówki przez całą noc."),
    ]
    assert "Fasolka po bretońsku: Fasolę namocz" in prep_reminder.message(found)


def test_reminder_sent_once_after_8_pm_and_can_be_switched_off(client, monkeypatch):
    sent = []
    monkeypatch.setattr(timer_notify, "enabled", lambda: True)
    monkeypatch.setattr(timer_notify, "send", lambda title, message, time_sensitive=True: sent.append(message) or True)
    today = date.today()
    make = make_recipe(client, "Gołąbki", ["Kapustę wyjmij z zamrażarki dzień wcześniej i rozmroź."])
    plan(client, make, today + timedelta(days=1))
    evening = datetime.combine(today, datetime.min.time()).replace(hour=20, minute=5)

    assert prep_reminder.check(evening.replace(hour=19)) is False  # za wcześnie
    assert prep_reminder.check(evening) is True
    assert prep_reminder.check(evening.replace(minute=30)) is False  # drugi raz tego dnia już nie
    assert len(sent) == 1 and "Gołąbki" in sent[0]

    # Wyłączone w Ustawieniach (tylko właściciel) - nic nie idzie
    assert client.get("/api/timers/prep-reminder").json() == {"enabled": True, "available": True}
    assert client.put("/api/timers/prep-reminder", json={"enabled": False}).json()["enabled"] is False
    assert prep_reminder.check(evening + timedelta(days=1)) is False
    assert len(sent) == 1


def test_no_reminder_without_ha_notify(client, monkeypatch):
    monkeypatch.setattr(timer_notify, "enabled", lambda: False)
    assert prep_reminder.check(datetime.now().replace(hour=21)) is False
    assert client.get("/api/timers/prep-reminder").json()["available"] is False


def test_shopping_sensor_counts_items_by_aisle(client):
    client.post("/api/shopping/clear", params={"only_checked": "false"})
    for text in ("mleko", "chleb", "pomidory"):
        client.post("/api/shopping", json={"text": text})
    bought = client.post("/api/shopping", json={"text": "masło"}).json()
    client.patch(f"/api/shopping/{bought['id']}", json={"checked": True})
    with SessionLocal() as db:
        body = plan_sensor.shopping_state(db)
    assert body["state"] == 3
    assert sorted(body["attributes"]["items"]) == ["chleb", "mleko", "pomidory"]
    assert sum(len(v) for v in body["attributes"]["aisles"].values()) == 3
    assert "masło" not in str(body["attributes"]["aisles"])


def test_shopping_sensor_is_sent_with_the_plan(client, monkeypatch):
    settings = plan_sensor.get_settings()
    monkeypatch.setattr(settings, "ha_url", "http://ha.local:8123")
    monkeypatch.setattr(settings, "ha_token", "token")
    urls = []

    class Response:
        status_code = 200

    monkeypatch.setattr(plan_sensor.httpx, "post", lambda url, json, timeout, headers: urls.append(url) or Response())
    plan_sensor.publish()
    assert "http://ha.local:8123/api/states/sensor.przepisy_zakupy" in urls
    assert "http://ha.local:8123/api/states/sensor.przepisy_dzis" in urls


def test_only_the_owner_list_refreshes_the_sensor(client, monkeypatch):
    sent = []
    monkeypatch.setattr(plan_sensor, "publish_in_background", lambda: sent.append(1))
    assert client.post("/api/auth/accounts", json={"name": "Domownik", "password": "domownik1"}).status_code == 201
    member = TestClient(app)
    assert member.post("/api/auth/login", json={"name": "Domownik", "password": "domownik1"}).status_code == 204
    item = member.post("/api/shopping", json={"text": "kefir"}).json()
    member.delete(f"/api/shopping/{item['id']}")
    member.post("/api/shopping/clear", params={"only_checked": "false"})
    assert sent == []  # czujnik w HA pokazuje listę właściciela
    item = client.post("/api/shopping", json={"text": "mleko"}).json()
    client.delete(f"/api/shopping/{item['id']}")
    client.post("/api/shopping/clear", params={"only_checked": "false"})
    assert len(sent) == 3
    with SessionLocal() as db:
        leaflet = PromoLeaflet(store="Biedronka", title="Gazetka", url="https://example.com/gazetka",
                               valid_from=date.today(), valid_to=date.today())
        promo = Promotion(leaflet=leaflet, name="Masło ekstra", ingredient="masło", price="4,99 zł")
        db.add(promo)
        db.commit()
        promo_id = promo.id
    assert client.post(f"/api/promotions/{promo_id}/shopping").status_code == 201
    assert len(sent) == 4


def test_steps_that_do_not_need_the_evening_before():
    for text in ("Odstaw na 1 h do wyrośnięcia.", "Dodaj ogórki marynowane.", "Wsyp rozmrożony groszek.",
                 "Wlej zakwas i zagotuj.", "Gotuj 20 minut."):
        assert prep_reminder._snippet(text) == "", text
    for text in ("Fasolę namocz na noc.", "Mięso zamarynuj.", "Odstaw na 12 h w chłodne miejsce.",
                 "Wyjmij z zamrażarki i rozmroź w lodówce."):
        assert prep_reminder._snippet(text), text


def test_reminder_tries_again_when_home_assistant_is_down(client, monkeypatch):
    results = [False, True]
    monkeypatch.setattr(timer_notify, "enabled", lambda: True)
    monkeypatch.setattr(timer_notify, "send", lambda title, message, time_sensitive=True: results.pop(0))
    day = date.today() + timedelta(days=10)
    plan(client, make_recipe(client, "Ciecierzyca", ["Ciecierzycę namocz na noc."]), day + timedelta(days=1))
    evening = datetime.combine(day, datetime.min.time()).replace(hour=20)
    assert prep_reminder.check(evening) is False  # HA nie odpowiedział
    assert prep_reminder.check(evening.replace(minute=5)) is True  # za 5 minut się udało


def test_many_changes_are_sent_by_one_background_worker(client, monkeypatch):
    settings = plan_sensor.get_settings()
    monkeypatch.setattr(settings, "ha_url", "http://ha.local:8123")
    monkeypatch.setattr(settings, "ha_token", "token")
    started = threading.Event()
    release = threading.Event()
    calls = []

    def slow_publish():
        calls.append(1)
        started.set()
        release.wait(5)

    monkeypatch.setattr(plan_sensor, "publish", slow_publish)
    REAL_PUBLISH_IN_BACKGROUND()
    started.wait(5)
    for _ in range(10):  # zmiany w trakcie wysyłania - łączą się w jedno kolejne wysłanie
        REAL_PUBLISH_IN_BACKGROUND()
    release.set()
    for _ in range(50):
        if plan_sensor._worker is None:
            break
        time.sleep(0.05)
    assert plan_sensor._worker is None
    assert len(calls) == 2
