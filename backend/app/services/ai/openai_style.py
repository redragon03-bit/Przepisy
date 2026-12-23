"""Groq, Mistral i Grok (xAI) - API w stylu OpenAI, wspólna obsługa."""

import base64
import json
import logging
import re

import httpx
from pydantic import BaseModel, ValidationError

from ...config import (
    DEFAULT_GROQ_MODEL,
    DEFAULT_MISTRAL_MODEL,
    DEFAULT_XAI_MODEL,
    GROQ_MAX_IMAGES,
    GROQ_VISION_MODEL,
    get_settings,
)
from .. import usage
from .base import AiError, Content, _limit, _timeout

log = logging.getLogger(__name__)


def _ask_openai_style(name: str, url: str, api_key: str, model: str, default_model: str,
                      content: Content, system: str, schema: type[BaseModel]) -> BaseModel:
    """Groq i Mistral: proszą o JSON, a my sprawdzamy, czy pasuje do klasy `schema`.

    Nie każdy ich model obsługuje ścisły format odpowiedzi, więc schemat JSON
    dopisujemy do instrukcji, a odpowiedź sprawdza Pydantic.
    """
    instructions = (
        f"{system}\n\nOdpowiedz wyłącznie jednym obiektem JSON zgodnym z tym schematem JSON "
        f"(bez komentarzy i bez bloku ```):\n{json.dumps(schema.model_json_schema(), ensure_ascii=False)}"
    )
    if all(isinstance(item, str) for item in content):
        user: str | list = "\n\n".join(content)
    else:
        user = [
            {"type": "text", "text": item} if isinstance(item, str) else {
                "type": "image_url",
                "image_url": {"url": "data:image/jpeg;base64," + base64.standard_b64encode(item).decode("ascii")},
            }
            for item in content
        ]
    chat = _limit.get() is not None
    body = {
        "model": model,
        "messages": [{"role": "system", "content": instructions}, {"role": "user", "content": user}],
        "response_format": {"type": "json_object"},
        "temperature": 0.2,
        # Darmowe limity liczą też zarezerwowaną długość odpowiedzi - w czacie wystarczy krótsza
        "max_tokens": 2000 if chat else 8000,
    }
    if model.startswith("openai/gpt-oss"):
        # Model "myśli" przed odpowiedzią; do przepisów wystarczy krótko
        body["reasoning_effort"] = "low"
    if model == GROQ_VISION_MODEL:
        body["reasoning_effort"] = "none"
        # Darmowy limit to 8 tys. tokenów na minutę, a jedno zdjęcie to 2 tys. - na odpowiedź zostaje mniej
        images = sum(not isinstance(item, str) for item in content)
        body["max_tokens"] = min(body["max_tokens"], 3000 if images == 1 else 2000)
    try:
        response = httpx.post(url, timeout=_timeout() or 180, headers={"Authorization": f"Bearer {api_key}"}, json=body)
    except httpx.TimeoutException as exc:
        raise AiError(f"{name} nie odpowiedział na czas.") from exc
    except httpx.HTTPError as exc:
        raise AiError(f"Brak połączenia z {name}.") from exc
    if response.status_code in (401, 403):
        raise AiError(f"Nieprawidłowy klucz API {name}.")
    if response.status_code == 402:
        raise AiError(f"Konto {name} nie ma aktywnego planu - włącz go albo usuń klucz z ustawień dodatku.")
    if response.status_code in (400, 404) and "model" in response.text and (
            "not_found" in response.text or "does not exist" in response.text or "decommissioned" in response.text):
        # Dostawca wycofał model ustawiony w dodatku - używamy aktualnego domyślnego
        if model != default_model:
            log.warning("%s: model %s niedostępny - używam %s", name, model, default_model)
            return _ask_openai_style(name, url, api_key, default_model, default_model, content, system, schema)
        # xAI często wycofuje modele - bierzemy aktualny model Grok z ich listy
        replacement = _current_model(url, api_key, model) if name == "Grok" else None
        if replacement:
            log.warning("%s: model %s niedostępny - używam %s", name, model, replacement)
            return _ask_openai_style(name, url, api_key, replacement, replacement, content, system, schema)
        if model == GROQ_VISION_MODEL:  # tego modelu nie ustawia się w dodatku
            raise AiError(f"{name} nie ma już modelu do czytania zdjęć.")
        raise AiError(f"{name} nie ma już modelu {model} - zmień model w ustawieniach dodatku.")
    if response.status_code == 413:
        raise AiError(f"Zapytanie jest za duże dla darmowego limitu {name}.")
    if response.status_code == 429:
        usage.note_rate_limit()
        raise AiError(f"Wyczerpany limit zapytań do {name} - spróbuj za chwilę.")
    if response.status_code >= 500:
        raise AiError(f"{name} jest teraz przeciążony - spróbuj za kilka minut.")
    if response.status_code >= 400:
        raise AiError(f"Błąd AI {name}: {response.text[:300]}")
    answer = response.json()
    tokens = answer.get("usage") or {}
    usage.note_tokens(tokens.get("prompt_tokens"), tokens.get("completion_tokens"))
    choice = answer["choices"][0]
    if choice.get("finish_reason") == "length":
        raise AiError("AI nie dokończyło odpowiedzi - przepis jest za długi.")
    text = (choice["message"].get("content") or "").strip()
    # Na wszelki wypadek usuwamy ```json ... ```, gdyby model je dodał
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        return schema.model_validate_json(text)
    except ValidationError as exc:
        raise AiError(f"{name} nie zwróciło poprawnej odpowiedzi - spróbuj jeszcze raz.") from exc


def _ask_groq(content: Content, system: str, schema: type[BaseModel]) -> BaseModel:
    settings = get_settings()
    model, default = settings.groq_model, DEFAULT_GROQ_MODEL
    images = sum(not isinstance(item, str) for item in content)
    if images > GROQ_MAX_IMAGES:
        raise AiError(f"Groq czyta najwyżej {GROQ_MAX_IMAGES} zdjęcia naraz.")
    if images:
        model = default = GROQ_VISION_MODEL
    return _ask_openai_style("Groq", "https://api.groq.com/openai/v1/chat/completions",
                             settings.groq_api_key, model, default, content, system, schema)


def _ask_mistral(content: Content, system: str, schema: type[BaseModel]) -> BaseModel:
    settings = get_settings()
    return _ask_openai_style("Mistral", "https://api.mistral.ai/v1/chat/completions",
                             settings.mistral_api_key, settings.mistral_model, DEFAULT_MISTRAL_MODEL,
                             content, system, schema)



def _current_model(chat_url: str, api_key: str, missing: str) -> str | None:
    """Aktualny model z listy dostawcy: najchętniej szybki Grok bez "myślenia"."""
    try:
        response = httpx.get(chat_url.replace("/chat/completions", "/models"), timeout=15,
                             headers={"Authorization": f"Bearer {api_key}"})
        ids = [item["id"] for item in response.json().get("data", [])]
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return None
    ids = [i for i in ids if i.startswith("grok") and i != missing and "image" not in i and "code" not in i]

    def preference(model_id: str) -> tuple:
        return ("fast" not in model_id, "non-reasoning" not in model_id, model_id)

    return sorted(ids, key=preference)[0] if ids else None


def _ask_xai(content: Content, system: str, schema: type[BaseModel]) -> BaseModel:
    settings = get_settings()
    return _ask_openai_style("Grok", "https://api.x.ai/v1/chat/completions",
                             settings.xai_api_key, settings.xai_model, DEFAULT_XAI_MODEL, content, system, schema)
