"""0.29.1: „To różne produkty” zapamiętuje wybór - te nazwy nie wracają w „Znajdź podwójne składniki”."""

from app.routers import ingredients as ingredients_router
from app.services import ai
from app.services.ingredients import mark_different, split_marked_different
from tests.test_api import make_recipe


def _with_ai_groups(client, monkeypatch, groups):
    monkeypatch.setattr(ai.get_settings(), "gemini_api_key", "test")
    monkeypatch.setattr(ai, "find_duplicate_ingredients", lambda _: groups)


def test_marked_different_never_comes_back(client, monkeypatch):
    for i in range(3):
        make_recipe(client, f"Spaghetti {i}", ["makaron"])
    make_recipe(client, "Naleśniki", ["mąka"])
    _with_ai_groups(client, monkeypatch, [["makaron", "mąka"]])
    assert [g["keep"] for g in client.get("/api/ingredients/duplicates").json()] == ["makaron"]

    assert client.post("/api/ingredients/different", json={"names": ["makaron", "mąka"]}).status_code == 204
    assert client.get("/api/ingredients/duplicates").json() == []
    # Drugi raz to samo - bez błędu i bez powrotu
    client.post("/api/ingredients/different", json={"names": ["mąka", "makaron"]})
    assert client.get("/api/ingredients/duplicates").json() == []


def test_marked_pair_does_not_hide_the_rest_of_group(client, monkeypatch):
    make_recipe(client, "Placki", ["ziemniak"])
    make_recipe(client, "Zupa", ["kartofel"])
    make_recipe(client, "Frytki", ["batat"])
    _with_ai_groups(client, monkeypatch, [["ziemniak", "kartofel", "batat"]])
    client.post("/api/ingredients/different", json={"names": ["ziemniak", "batat"]})
    groups = client.get("/api/ingredients/duplicates").json()
    assert all("batat" not in [g["keep"], *g["others"]] or "ziemniak" not in [g["keep"], *g["others"]] for g in groups)
    assert any({"ziemniak", "kartofel"} <= {g["keep"], *g["others"]} for g in groups)


def test_split_marked_different(client):
    pairs_groups = [["a", "b", "c"], ["x", "y"]]
    assert split_marked_different(pairs_groups) == pairs_groups  # bez zapisanych par bez zmian


def test_split_puts_synonym_with_its_product(client):
    mark_different(["ziemniak", "batat"])
    # „kartofel” to ten sam produkt co „ziemniak”, więc trafia do niego, a nie do batatów
    assert split_marked_different([["batat", "bataty", "ziemniak", "kartofel"]]) == [
        ["batat", "bataty"],
        ["ziemniak", "kartofel"],
    ]


def test_write_error_is_reported(client, monkeypatch):
    def broken(names):
        raise OSError("dysk pełny")

    monkeypatch.setattr(ingredients_router, "mark_different", broken)
    response = client.post("/api/ingredients/different", json={"names": ["makaron", "mąka"]})
    assert response.status_code == 500


def test_different_needs_two_names(client):
    assert client.post("/api/ingredients/different", json={"names": ["makaron"]}).status_code == 422
    assert client.post("/api/ingredients/different", json={"names": ["", "makaron"]}).status_code == 422
    # Ta sama nazwa po normalizacji nie tworzy pary
    assert client.post("/api/ingredients/different", json={"names": ["makaron", " Makaron "]}).status_code == 204
