"""0.29.0: rozmazane zdjęcia bez większej wersji trafiają na listę do wyboru podobnego zdjęcia."""

from app.services import fetcher, image_search
from tests.test_release_0261 import _recipe_with_image, picture


def _no_bigger_version(monkeypatch):
    page = '<html><head><meta property="og:image" content="https://blog.pl/inne.jpg"></head></html>'
    monkeypatch.setattr(fetcher, "fetch_html", lambda url: (page, url))
    monkeypatch.setattr(fetcher, "fetch_image", lambda url: picture(1280, 960, color=(200, 30, 30)))


def test_checked_recipe_lands_on_list_and_is_not_searched_again(client, monkeypatch):
    recipe = _recipe_with_image(client, picture(320, 240))
    status = client.get("/api/recipes/image-upgrade").json()
    assert status["unchecked"] == 1 and status["left"] == []

    _no_bigger_version(monkeypatch)
    client.post("/api/recipes/image-upgrade")
    status = client.get("/api/recipes/image-upgrade").json()
    assert status["unchecked"] == 0 and status["low_res"] == 1
    assert [r["id"] for r in status["left"]] == [recipe["id"]]
    assert status["left"][0]["title"] == "Chmurka z chia"
    assert status["left"][0]["thumb_url"].startswith("/media/thumb/")

    # Drugie stuknięcie nie pobiera strony źródłowej jeszcze raz
    def fail(url):
        raise AssertionError("strona sprawdzona drugi raz")

    monkeypatch.setattr(fetcher, "fetch_html", fail)
    client.post("/api/recipes/image-upgrade")
    assert client.get("/api/recipes/image-upgrade").json()["total"] == 0


def test_recipe_without_source_lands_on_list(client):
    recipe = _recipe_with_image(client, picture(320, 240), source_url="")
    client.post("/api/recipes/image-upgrade")
    assert [r["id"] for r in client.get("/api/recipes/image-upgrade").json()["left"]] == [recipe["id"]]


def test_keep_image_hides_recipe(client, monkeypatch):
    recipe = _recipe_with_image(client, picture(320, 240))
    _no_bigger_version(monkeypatch)
    client.post("/api/recipes/image-upgrade")
    status = client.post(f"/api/recipes/{recipe['id']}/keep-image").json()
    assert status["left"] == [] and status["low_res"] == 0 and status["unchecked"] == 0


def test_new_photo_leaves_the_list(client, monkeypatch):
    recipe = _recipe_with_image(client, picture(320, 240))
    _no_bigger_version(monkeypatch)
    client.post("/api/recipes/image-upgrade")
    monkeypatch.setattr(fetcher, "fetch_image", lambda url: picture(1280, 960))
    monkeypatch.setattr(image_search.images, "fetch_best", lambda url: picture(1280, 960))
    client.post(f"/api/recipes/{recipe['id']}/image-from-url", json={"url": "https://blog.pl/duze.jpg"})
    status = client.get("/api/recipes/image-upgrade").json()
    assert status["left"] == [] and status["low_res"] == 0


def test_network_error_does_not_mark_as_checked(client, monkeypatch):
    _recipe_with_image(client, picture(320, 240))

    def broken(url):
        raise RuntimeError("chwilowy brak sieci")

    monkeypatch.setattr(image_search, "upgrade_image", broken)
    client.post("/api/recipes/image-upgrade")
    status = client.get("/api/recipes/image-upgrade").json()
    assert status["unchecked"] == 1 and status["left"] == []


def test_small_photo_picked_by_hand_stays_on_list(client, monkeypatch):
    recipe = _recipe_with_image(client, picture(320, 240))
    _no_bigger_version(monkeypatch)
    client.post("/api/recipes/image-upgrade")
    monkeypatch.setattr(image_search.images, "fetch_best", lambda url: picture(300, 200, color=(10, 10, 200)))
    client.post(f"/api/recipes/{recipe['id']}/image-from-url", json={"url": "https://blog.pl/male.jpg"})
    status = client.get("/api/recipes/image-upgrade").json()
    # Nadal rozmazane, ale nie wraca do „sprawdź stronę źródłową” - zostaje na liście
    assert status["unchecked"] == 0 and [r["id"] for r in status["left"]] == [recipe["id"]]
