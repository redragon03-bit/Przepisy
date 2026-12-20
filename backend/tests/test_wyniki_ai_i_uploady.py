"""Wyniki AI w pamięci są prywatne i ograniczone, a wysyłane pliki mają twardy limit.

Domownik nie zobaczy cudzej propozycji planu ani pomysłów z promocji po samym numerze.
"""

from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.routers import imports as imports_router
from app.routers import receipts as receipts_router
from app.services import ai, job_results
from app.services.job_results import JobResults


@pytest.fixture
def brother(client):
    assert client.post("/api/auth/accounts", json={"name": "Naszman", "password": "brat123"}).status_code == 201
    other = TestClient(app)
    assert other.post("/api/auth/login", json={"name": "naszman", "password": "brat123"}).status_code == 204
    return other


def test_cudza_propozycja_planu_wyglada_jak_wygasla(client, brother, monkeypatch):
    monkeypatch.setattr(ai, "suggest_plan", lambda context, days, wishes: ai.AiPlan(text="ok", days=[]))
    started = client.post("/api/plan/suggest", json={"days": [date.today().isoformat()]}).json()
    assert client.get(f"/api/plan/suggest/{started['id']}").status_code == 200
    assert brother.get(f"/api/plan/suggest/{started['id']}").status_code == 404


def test_cudze_pomysly_z_promocji_wygladaja_jak_wygasle(client, brother):
    started = client.post("/api/promotions/ideas", json={}).json()
    assert client.get(f"/api/promotions/ideas/{started['id']}").status_code == 200
    assert brother.get(f"/api/promotions/ideas/{started['id']}").status_code == 404


def test_wyniki_w_pamieci_maja_limit(monkeypatch):
    class Osoba:
        id = 3

    monkeypatch.setattr(job_results, "MAX_RESULTS", 3)
    wyniki: JobResults[str] = JobResults()
    class Inna:
        id = None

    wyniki.add(wyniki.new_id(), Inna(), "cudzy")
    for _ in range(5):
        numer = wyniki.new_id()
        wyniki.add(numer, Osoba(), f"wynik {numer}")
    assert wyniki.get(2, Osoba()) is None and wyniki.get(3, Osoba()) is None
    assert wyniki.get(6, Osoba()) == "wynik 6"
    # Wyniki drugiej osoby nie wypadły przez cudzą aktywność
    assert wyniki.get(1, Inna()) == "cudzy"


def test_zdjecia_importu_maja_limit_bez_naglowka_rozmiaru(client, monkeypatch):
    monkeypatch.setattr(imports_router, "MAX_FILE_BYTES", 10)
    response = client.post("/api/imports/images", files=[("files", ("a.jpg", b"x" * 100, "image/jpeg"))])
    assert response.status_code == 400 and "za duży" in response.json()["detail"]
    assert client.get("/api/imports").json() == []  # po odrzuceniu nie zostaje zadanie w kolejce


def test_zdjecia_paragonu_maja_limit(client, monkeypatch):
    from app import config

    monkeypatch.setattr(config.Settings, "ai_enabled", property(lambda self: True))
    monkeypatch.setattr(receipts_router, "MAX_FILE_BYTES", 10)
    client.put("/api/receipts/settings", json={"enabled": True})
    response = client.post("/api/receipts", files=[("files", ("a.jpg", b"x" * 100, "image/jpeg"))])
    assert response.status_code == 400 and "za duży" in response.json()["detail"]
