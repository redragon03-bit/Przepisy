"""0.32.1: zdjęcia tylko w formatach stron i telefonów (nowy Pillow), czat przyjmuje pełne 40 wiadomości."""

import io
import struct

import pytest
from PIL import Image

from app.config import get_settings
from app.services import ai, fetcher, images
from tests.test_api import make_recipe

SIZE = (60, 40)


def _picture(fmt: str, **options) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", SIZE, "#c85a1e").save(out, fmt, **options)
    return out.getvalue()


def _phone_hdr() -> bytes:
    """JPEG z drugim obrazkiem w środku (MPO), np. zdjęcie HDR z telefonu."""
    return _picture("MPO", save_all=True, append_images=[Image.new("RGB", SIZE, "white")])


def _photoshop() -> bytes:
    """Najprostszy poprawny plik PSD: 60x40, RGB, bez kompresji."""
    head = b"8BPS" + struct.pack(">H6xHIIHH", 1, 3, SIZE[1], SIZE[0], 8, 3)
    return head + struct.pack(">IIIH", 0, 0, 0, 0) + bytes(3 * SIZE[0] * SIZE[1])


ALLOWED = {
    "jpeg": lambda: _picture("JPEG"),
    "jpeg-hdr": _phone_hdr,
    "png": lambda: _picture("PNG"),
    "webp": lambda: _picture("WEBP"),
    "gif": lambda: _picture("GIF"),
    "avif": lambda: _picture("AVIF"),
}
REFUSED = {
    "psd": _photoshop,
    "tiff": lambda: _picture("TIFF"),
    "bmp": lambda: _picture("BMP"),
    "jpeg2000": lambda: _picture("JPEG2000"),
    "nie-obrazek": lambda: b"<html>to nie zdjecie</html>",
}


# --- zdjęcia: tylko znane formaty ---


@pytest.mark.parametrize("make", ALLOWED.values(), ids=ALLOWED.keys())
def test_photos_from_phones_and_pages_are_accepted(client, make):
    recipe = make_recipe(client, "Placki", [])
    response = client.post(f"/api/recipes/{recipe['id']}/image", files={"file": ("p", make(), "image/jpeg")})
    assert response.status_code == 200
    saved = get_settings().images_dir / response.json()["image_url"].removeprefix("/media/")
    with Image.open(saved) as image:
        assert image.format == "JPEG" and image.size == SIZE


@pytest.mark.parametrize("make", REFUSED.values(), ids=REFUSED.keys())
def test_other_formats_are_refused_and_the_old_photo_stays(client, make):
    recipe = make_recipe(client, "Placki", [])
    old = client.post(f"/api/recipes/{recipe['id']}/image",
                      files={"file": ("p.jpg", _picture("JPEG"), "image/jpeg")}).json()["image_url"]
    # Nazwa i typ udają zwykłe zdjęcie - liczy się zawartość pliku
    fake = {"file": ("p.jpg", make(), "image/jpeg")}
    response = client.post(f"/api/recipes/{recipe['id']}/image", files=fake)
    assert response.status_code == 400
    assert response.json()["detail"] == "Nie udało się odczytać obrazka"
    assert client.get(f"/api/recipes/{recipe['id']}").json()["image_url"] == old
    assert client.get(old).status_code == 200


def test_refused_format_in_cook_log_does_not_count_cooking(client):
    recipe = make_recipe(client, "Gulasz", [])
    response = client.post(f"/api/recipes/{recipe['id']}/cooked", data={"rating": "5"},
                           files={"photo": ("g.jpg", _photoshop(), "image/jpeg")})
    assert response.status_code == 400
    assert client.get(f"/api/recipes/{recipe['id']}").json()["cooked_count"] == 0


def test_refused_format_from_a_page_is_skipped(client, monkeypatch):
    page = {"https://a.example/okladka.jpg": _photoshop(), "https://a.example/danie.jpg": _picture("JPEG")}
    monkeypatch.setattr(fetcher, "fetch_image", page.__getitem__)
    assert images.download_image("https://a.example/okladka.jpg") is None
    assert images.download_first_good(list(page))  # import bierze następne zdjęcie z tej samej strony


# --- czat ---


def _talk(count: int) -> dict:
    return {"messages": [{"role": "assistant" if i % 2 else "user", "text": f"wiadomość {i + 1}"}
                         for i in range(count)]}


def test_chat_takes_40_messages(client, monkeypatch):
    # Tyle samo wysyła najwyżej aplikacja (MAX_SENT w frontend/src/lib/chatStore.ts)
    talks = []
    answer = ai.ChatAnswer(text="Zupa.", recipe_ids=[], new_recipe=None)
    monkeypatch.setattr(ai, "chat", lambda context, talk: talks.append(talk) or answer)
    assert client.post("/api/chat", json=_talk(40)).json()["text"] == "Zupa."
    assert "wiadomość 1\n" in talks[0] and talks[0].endswith("wiadomość 40")
    assert client.post("/api/chat", json=_talk(41)).status_code == 422
    assert len(talks) == 1
