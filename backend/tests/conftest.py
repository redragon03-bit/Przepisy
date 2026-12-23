"""Wspólne przygotowanie testów: osobny folder danych na każdy test."""

import os
import tempfile

import pytest

# Ustawiamy zmienne ZANIM zaimportujemy aplikację - config czyta je przy imporcie
os.environ["DATA_DIR"] = tempfile.mkdtemp()
os.environ["APP_PASSWORD"] = "tajne"
os.environ["ANTHROPIC_API_KEY"] = ""
os.environ["YTDLP_AUTO_UPDATE"] = "false"
os.environ["PROMO_AUTO_REFRESH"] = "false"

from fastapi.testclient import TestClient  # noqa: E402

from app.database import Base, engine, init_db  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture
def client():
    from app import auth
    from app.services import image_search

    auth._failures.clear()
    auth.forget_members()
    # Pamięć „Popraw rozmazane zdjęcia” nie może przechodzić z testu do testu
    image_search.checked_images.clear()
    image_search.kept_images.clear()
    image_search.upgrade_progress.update(running=False, done=0, improved=0, total=0)
    # Pary „to różne produkty” z poprzedniego testu
    from app.services import ingredients

    ingredients._different_file().unlink(missing_ok=True)
    auth.forget_owner_name()
    # Statystyki korzystania: zapisy z poprzedniego testu kończymy przed czyszczeniem bazy
    from app.services import usage

    usage.flush()
    usage.forget()
    Base.metadata.drop_all(engine)
    init_db()
    with TestClient(app) as test_client:
        test_client.post("/api/auth/login", json={"password": "tajne"})
        yield test_client


@pytest.fixture(autouse=True)
def no_image_search(monkeypatch):
    """Testy nie szukają zdjęć w internecie (chyba że test sam to podmieni)."""
    from app.services import image_search

    monkeypatch.setattr(image_search.web_search, "search_pages", lambda query: [])
    monkeypatch.setattr(image_search.ai, "search_recipe_pages", lambda title, names: [])
    monkeypatch.setattr(image_search, "_openverse", lambda query, limit, page=1: [])


@pytest.fixture(autouse=True)
def no_ha_sensor_threads(monkeypatch):
    """Zmiany planu i zakupów nie wysyłają czujników do HA w wątku w tle (test woła publish() sam)."""
    from app.services import plan_sensor

    monkeypatch.setattr(plan_sensor, "publish_in_background", lambda: None)
