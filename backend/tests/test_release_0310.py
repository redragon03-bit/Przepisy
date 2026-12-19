"""0.31.0: statystyki korzystania - czas, ekrany, przepisy, gotowanie, zakupy i zużycie AI na osobę."""

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import ai, usage
from app.services.ai import AiError, AiNutrition
from tests.test_api import make_recipe


@pytest.fixture
def brother(client):
    assert client.post("/api/auth/accounts", json={"name": "Naszman", "password": "brat123"}).status_code == 201
    other = TestClient(app)
    assert other.post("/api/auth/login", json={"name": "naszman", "password": "brat123"}).status_code == 204
    return other


def _stats(client, days=7):
    response = client.get(f"/api/stats?days={days}")
    assert response.status_code == 200
    return {a["name"]: a for a in response.json()["accounts"]}


@pytest.fixture
def fake_ai(monkeypatch):
    """Mistral odpowiada 429, Groq odpowiada (100 + 20 tokenów)."""
    monkeypatch.setattr(ai, "get_settings", lambda: SimpleNamespace(ai_providers=["mistral", "groq"]))

    def mistral(content, system, schema):
        usage.note_rate_limit()
        raise AiError("Wyczerpany limit zapytań do Mistral - spróbuj za chwilę.")

    def groq(content, system, schema):
        usage.note_tokens(100, 20)
        return schema.model_validate({"kcal": 500, "protein": 20, "fat": 10, "carbs": 60})

    monkeypatch.setattr(ai, "_ask_mistral", mistral)
    monkeypatch.setattr(ai, "_ask_groq", groq)


def test_only_owner_sees_stats(client, brother):
    assert brother.get("/api/stats").status_code == 403
    names = list(_stats(client))
    assert names == ["Właściciel", "Naszman"]


def test_time_and_screens_per_person(client, brother, monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(usage.time, "monotonic", lambda: clock[0])
    brother.get("/api/recipes", headers={"X-Ekran": "czat"})
    clock[0] += 120  # dwie minuty później, ten sam ekran - to samo wejście
    brother.get("/api/recipes", headers={"X-Ekran": "czat"})
    clock[0] += 30 * 60  # po półgodzinnej przerwie: liczymy minutę, nie 30
    brother.get("/api/recipes", headers={"X-Ekran": "zakupy"})
    brother.get("/api/recipes", headers={"X-Ekran": "<script>"})  # nieznany ekran pomijamy
    him = _stats(client)["Naszman"]
    assert him["active_days"] == 1
    assert him["minutes"] == 1 + 2 + 1
    assert him["last_seen"]
    assert {s["label"]: s["count"] for s in him["screens"]} == {"Czat": 1, "Zakupy": 1}
    # Właściciel też coś otworzył (GET /api/stats), ale bez nagłówka ekranu
    assert _stats(client)["Właściciel"]["screens"] == []


def test_password_header_not_counted(client, monkeypatch):
    other = TestClient(app)
    assert other.get("/api/recipes", headers={"X-App-Password": "tajne", "X-Ekran": "czat"}).status_code == 200
    assert _stats(client)["Właściciel"]["screens"] == []


def test_recipes_cooked_plan_and_shopping(client, brother):
    mine = make_recipe(client, "Gulasz", ["wołowina"])
    his = make_recipe(brother, "Placki", ["ziemniak", "jajko"])
    brother.post(f"/api/recipes/{his['id']}/cooked", json={})
    brother.post(f"/api/recipes/{his['id']}/cooked", json={})
    brother.post(f"/api/recipes/{mine['id']}/cooked", json={})
    from datetime import date

    brother.post("/api/plan", json={"recipe_id": mine["id"], "day": date.today().isoformat()})
    brother.post("/api/shopping", json={"text": "mleko"})
    brother.post("/api/shopping/from-recipe", json={"recipe_id": his["id"]})
    stats = _stats(client)
    him, me = stats["Naszman"], stats["Właściciel"]
    assert him["recipes_added"] == 1 and me["recipes_added"] == 1
    assert him["recipes_by_source"] == [{"key": "manual", "label": "ręcznie", "count": 1}]
    assert him["cooked"] == 3
    assert [(r["title"], r["count"]) for r in him["top_cooked"]] == [("Placki", 2), ("Gulasz", 1)]
    assert him["plan_days"] == 1
    assert him["shopping_added"] == 3  # mleko + ziemniak + jajko
    assert me["cooked"] == 0 and me["shopping_added"] == 0


def test_ai_usage_per_person_feature_and_provider(client, brother, fake_ai):
    account = [u for u in client.get("/api/auth/accounts").json() if u["name"] == "Naszman"][0]["id"]
    token = usage.set_account(account)
    try:
        assert isinstance(ai.estimate_nutrition("Placki", "2", ["mąka"]), AiNutrition)
    finally:
        usage.reset_account(token)
    him = _stats(client)["Naszman"]
    assert him["ai_calls"] == 1 and him["ai_failures"] == 1 and him["ai_rate_limited"] == 1
    assert him["ai_tokens"] == 120
    assert him["ai_features"] == [{"key": "kalorie", "label": "Kalorie", "count": 1}]
    providers = {p["provider"]: p for p in him["ai_providers"]}
    assert providers["Groq"]["calls"] == 1 and providers["Groq"]["tokens_in"] == 100
    assert providers["Mistral"]["failures"] == 1 and providers["Mistral"]["rate_limited"] == 1
    assert _stats(client)["Właściciel"]["ai_calls"] == 0


def test_ai_from_background_job_counts_for_requester(client, brother, fake_ai, monkeypatch):
    """Import w tle (BackgroundTasks) liczy się osobie, która go zlecił(a)."""
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "groq_api_key", "q")

    def groq(content, system, schema):
        usage.note_tokens(10, 5)
        return schema.model_validate({"recipes": []})

    monkeypatch.setattr(ai, "_ask_groq", groq)
    assert brother.post("/api/imports/text", json={"text": "Placki: mąka, mleko"}).status_code == 202
    him = _stats(client)["Naszman"]
    assert him["ai_features"] == [{"key": "import", "label": "Import przepisów", "count": 1}]
    assert him["ai_tokens"] == 15


def test_background_ai_has_own_row(client, fake_ai):
    assert "Aplikacja w tle" not in _stats(client)
    ai.estimate_nutrition("Placki", "2", ["mąka"])  # bez zapytania = wątek aplikacji
    background = _stats(client)["Aplikacja w tle"]
    assert background["account"] == usage.BACKGROUND and background["ai_calls"] == 1


def test_gemini_key_label_and_429(client, monkeypatch):
    from app.config import get_settings
    from app.services.ai import gemini
    from tests.test_release_0180 import RESULT, _quota

    settings = get_settings()
    for name, value in {"gemini_api_key": "k1", "gemini_api_key_2": "k2", "gemini_api_key_3": "",
                        "groq_api_key": "", "mistral_api_key": "", "anthropic_api_key": "", "xai_api_key": "",
                        "ai_provider": "auto", "ai_order": ""}.items():
        monkeypatch.setattr(settings, name, value)
    monkeypatch.setattr(gemini, "_key_exhausted_until", {})
    monkeypatch.setattr(gemini.time, "sleep", lambda seconds: None)

    def make_client(api_key):
        class Models:
            def generate_content(self, model, contents, config):
                if api_key == "k1":
                    raise _quota()
                return SimpleNamespace(parsed=RESULT, usage_metadata=SimpleNamespace(
                    prompt_token_count=7, candidates_token_count=3))
        return SimpleNamespace(models=Models())

    monkeypatch.setattr(gemini.genai, "Client", make_client)
    ai.recipes_from_text("Placki: mąka, mleko")
    providers = {p["provider"]: p for p in _stats(client)["Aplikacja w tle"]["ai_providers"]}
    assert providers["Gemini (klucz 2)"]["calls"] == 1
    assert providers["Gemini (klucz 2)"]["tokens_in"] == 7
    assert providers["Gemini (klucz 1)"]["rate_limited"] == 2  # główny i zapasowy model


def test_period_and_delete_account(client, brother):
    from datetime import date, datetime, timedelta

    from app.database import SessionLocal
    from app.models import UsageActivity

    account = [u for u in client.get("/api/auth/accounts").json() if u["name"] == "Naszman"][0]["id"]
    with SessionLocal() as db:
        old = date.today() - timedelta(days=20)
        db.add(UsageActivity(account=account, day=old, seconds=600, last_seen=datetime.combine(old, datetime.min.time())))
        db.commit()
    assert _stats(client, 7)["Naszman"]["minutes"] < 10
    assert _stats(client, 30)["Naszman"]["minutes"] >= 10
    assert client.get("/api/stats?days=0").json()["tracking_since"] == old.isoformat()
    assert client.delete(f"/api/auth/accounts/{account}").status_code == 200
    with SessionLocal() as db:
        assert db.query(UsageActivity).filter_by(account=account).count() == 0


def test_delete_account_does_not_wait_for_locked_stats(client, brother):
    """Zapisy statystyk w kolejce nie blokują usuwania konta (wcześniej 5 s czekania na blokadę SQLite)."""
    import time

    account = [u for u in client.get("/api/auth/accounts").json() if u["name"] == "Naszman"][0]["id"]
    usage._safe(lambda: time.sleep(0.3))
    usage.count("zakupy")
    started = time.perf_counter()
    assert client.delete(f"/api/auth/accounts/{account}").status_code == 200
    assert time.perf_counter() - started < 2
