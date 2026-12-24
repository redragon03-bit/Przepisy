"""Konfiguracja aplikacji.

Wartości czytamy ze zmiennych środowiskowych (albo z pliku `.env`).
Gdy aplikacja działa jako dodatek Home Assistant, HA zapisuje opcje
z interfejsu do pliku `/data/options.json` - wtedy bierzemy je stamtąd.
"""

import json
import os
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Opcje z Home Assistant -> nazwy zmiennych środowiskowych
HA_OPTIONS_FILE = Path("/data/options.json")
HA_OPTION_TO_ENV = {
    "app_password": "APP_PASSWORD",
    "anthropic_api_key": "ANTHROPIC_API_KEY",
    "claude_model": "CLAUDE_MODEL",
    "ai_provider": "AI_PROVIDER",
    "gemini_api_key": "GEMINI_API_KEY",
    "gemini_api_key_2": "GEMINI_API_KEY_2",
    "gemini_api_key_3": "GEMINI_API_KEY_3",
    "gemini_model": "GEMINI_MODEL",
    "gemini_fallback_model": "GEMINI_FALLBACK_MODEL",
    "groq_api_key": "GROQ_API_KEY",
    "groq_model": "GROQ_MODEL",
    "xai_api_key": "XAI_API_KEY",
    "xai_model": "XAI_MODEL",
    "ai_order": "AI_ORDER",
    "mistral_api_key": "MISTRAL_API_KEY",
    "mistral_model": "MISTRAL_MODEL",
    "ha_todo_entity": "HA_TODO_ENTITY",
    "ha_notify": "HA_NOTIFY",
    "promo_stores": "PROMO_STORES",
}
# Pliki certyfikatu z folderu /ssl w HA (patrz serve.py)
# (opcja, zmienna, nazwa domyślna - także dla starszych instalacji, które tej opcji jeszcze nie mają)
HA_SSL_OPTIONS = [("certfile", "SSL_CERTFILE", "tailscale.crt"), ("keyfile", "SSL_KEYFILE", "tailscale.key")]


def _load_home_assistant_options() -> None:
    """Przepisuje opcje dodatku HA do zmiennych środowiskowych (jeśli plik istnieje)."""
    if not HA_OPTIONS_FILE.exists():
        return
    options = json.loads(HA_OPTIONS_FILE.read_text())
    for option, env_name in HA_OPTION_TO_ENV.items():
        value = options.get(option)
        # "-" to "puste" - starsze wersje dodatku wymagały wpisania czegoś w każde pole
        if value and value != "-":
            os.environ[env_name] = str(value)
    for option, env_name, default in HA_SSL_OPTIONS:
        value = options.get(option) or default
        if value != "-":
            os.environ[env_name] = f"/ssl/{value}"


# Domyślna kolejność AI (gdy w ustawieniu AI_ORDER nie podano własnej). Claude jest płatny -
# skoro podano do niego klucz, to celowo, więc idzie pierwszy; darmowe są kolejnymi zapasami.
AI_ORDER = ["anthropic", "gemini", "xai", "groq", "mistral"]
# Nazwy, które można wpisać w AI_ORDER (np. "grok" zamiast "xai", "claude" zamiast "anthropic")
AI_ALIASES = {"claude": "anthropic", "grok": "xai", "google": "gemini"}

# Modele używane, gdy ten z ustawień zostanie wycofany przez dostawcę
DEFAULT_GROQ_MODEL = "openai/gpt-oss-120b"
# Domyślny model Groq nie czyta zdjęć - te wysyłamy do osobnego modelu (najwyżej 3 zdjęcia naraz)
GROQ_VISION_MODEL = "qwen/qwen3.8-27b"
GROQ_MAX_IMAGES = 3
DEFAULT_MISTRAL_MODEL = "mistral-small-latest"
DEFAULT_XAI_MODEL = "grok-4-1-fast-non-reasoning"


def split_keys(*values: str) -> list[str]:
    """Klucze API z kilku pól; w jednym polu można też wpisać kilka po przecinku. Bez powtórzeń."""
    keys = [key.strip() for value in values for key in (value or "").replace("\n", ",").split(",")]
    return list(dict.fromkeys(key for key in keys if key and key != "-"))


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Folder na bazę danych i obrazki. W Dockerze to /data.
    data_dir: Path = Path("./data")
    # Hasło do aplikacji. Puste = brak logowania (tylko do testów w domu!).
    app_password: str = ""
    # Klucz do podpisywania ciasteczka sesji. Puste = wygeneruj i zapisz w data_dir.
    secret_key: str = ""
    # Który AI pytać najpierw: "anthropic" (Claude), "gemini" (Google), "xai" (Grok), "groq",
    # "mistral" albo "auto" (kolejność z ai_order). Gdy pierwszy AI zawiedzie
    # (np. wyczerpany darmowy limit), próbujemy kolejnych, do których podano klucz.
    # Bez żadnego klucza import działa bez AI (bez tłumaczenia i screenów).
    ai_provider: str = "auto"
    anthropic_api_key: str = ""
    claude_model: str = "claude-sonnet-5-5"
    # Klucz z https://aistudio.google.com (ma darmowy limit zapytań)
    gemini_api_key: str = ""
    # Klucze z kolejnych kont Google - gdy limit pierwszego się wyczerpie, pytamy następnym
    gemini_api_key_2: str = ""
    gemini_api_key_3: str = ""
    # "-latest" = zawsze aktualny model Flash, nie trzeba zmieniać po premierach
    gemini_model: str = "gemini-flash-latest"
    # Model próbowany, gdy główny jest przeciążony. Puste = bez zapasowego.
    gemini_fallback_model: str = "gemini-flash-lite-latest"
    # Groq - darmowy klucz z https://console.groq.com (bez karty). Zdjęcia czyta osobny
    # model (GROQ_VISION_MODEL), niezależnie od groq_model.
    groq_api_key: str = ""
    groq_model: str = DEFAULT_GROQ_MODEL
    # Grok (xAI) - klucz z https://console.x.ai. Model wycofany przez xAI zastępujemy
    # aktualnym modelem Grok z listy xAI (patrz openai_style.py).
    xai_api_key: str = ""
    xai_model: str = DEFAULT_XAI_MODEL
    # Własna kolejność AI, po przecinku, np. "gemini,grok,mistral". AI spoza listy (z kluczem)
    # pytamy na końcu, w kolejności domyślnej. Puste = kolejność domyślna (AI_ORDER).
    ai_order: str = ""
    # Mistral - https://console.mistral.ai (płatny za użycie; darmowe konto nie obejmuje już API)
    mistral_api_key: str = ""
    mistral_model: str = DEFAULT_MISTRAL_MODEL
    # Wysyłanie listy zakupów do Home Assistant (lista "Do zrobienia").
    # Jako dodatek HA adres i token są ustawiane automatycznie (SUPERVISOR_TOKEN).
    # Poza HA: adres, np. http://homeassistant.local:8123, i token długoterminowy
    # (profil użytkownika HA -> Bezpieczeństwo -> Tokeny długoterminowe).
    ha_url: str = ""
    ha_token: str = ""
    ha_todo_entity: str = "todo.shopping_list"
    # Powiadomienie na telefon, gdy minutnik się skończy: usługa notify w HA, np.
    # "mobile_app_iphone" (aplikacja Home Assistant na iPhonie). Kilka - po przecinku. Puste = wyłączone.
    ha_notify: str = ""
    # Sieci, z których gazetek czytamy promocje (po przecinku, nazwy jak na blix.pl/sklep/...).
    # Puste = bez promocji. Lidl z jego strony, pozostałe z Blixa (patrz services/promotions.py).
    promo_stores: str = "lidl,biedronka,kaufland"
    # Co 12 godzin sprawdzaj, czy są nowe gazetki
    promo_auto_refresh: bool = True
    # W nocy AI czyta obrazki stron głównych gazetek z Blixa (ceny, których nie ma w tekście)
    promo_read_pages: bool = True
    # Raz w tygodniu pobieraj najnowszy yt-dlp (import filmów z TikToka itp.)
    ytdlp_auto_update: bool = True
    # HTTPS (patrz serve.py): certyfikat i klucz, np. z Tailscale. Puste = tylko http.
    ssl_certfile: Path | None = None
    ssl_keyfile: Path | None = None
    https_port: int = 8443
    # Folder ze zbudowanym frontendem (frontend/dist). Puste = nie serwujemy frontendu.
    static_dir: Path | None = None

    @property
    def database_url(self) -> str:
        return f"sqlite:///{self.data_dir / 'przepisy.db'}"

    @property
    def images_dir(self) -> Path:
        return self.data_dir / "images"

    @property
    def thumbs_dir(self) -> Path:
        return self.data_dir / "thumbs"

    @property
    def promo_dir(self) -> Path:
        """Wycinki produktów z gazetek (znikają razem z gazetką, nie ma ich w kopii zapasowej)."""
        return self.data_dir / "promo"

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def gemini_keys(self) -> list[str]:
        """Wszystkie klucze Gemini, w kolejności używania."""
        return split_keys(self.gemini_api_key, self.gemini_api_key_2, self.gemini_api_key_3)

    @property
    def ai_order_list(self) -> list[str]:
        """Kolejność AI: wybrany w AI_PROVIDER, potem z AI_ORDER (ustawienie), potem reszta domyślnie."""
        custom = [AI_ALIASES.get(name, name) for name in split_keys(self.ai_order.lower())]
        order = [name for name in custom if name in AI_ORDER] + AI_ORDER
        if self.ai_provider in AI_ORDER:
            order.insert(0, self.ai_provider)
        return list(dict.fromkeys(order))

    @property
    def ai_providers(self) -> list[str]:
        """AI z kluczem, w kolejności pytania (patrz ai_order_list)."""
        keys = {
            "anthropic": self.anthropic_api_key,
            "gemini": self.gemini_keys,
            "xai": self.xai_api_key,
            "groq": self.groq_api_key,
            "mistral": self.mistral_api_key,
        }
        return [name for name in self.ai_order_list if keys[name]]

    @property
    def active_ai_provider(self) -> str | None:
        """Pierwszy AI, którego pytamy, albo None, gdy nie ma żadnego klucza."""
        providers = self.ai_providers
        return providers[0] if providers else None

    @property
    def ai_enabled(self) -> bool:
        return self.active_ai_provider is not None

    @property
    def home_assistant(self) -> tuple[str, str] | None:
        """(adres API HA, token) albo None, gdy wysyłka do HA nie jest skonfigurowana."""
        supervisor_token = os.environ.get("SUPERVISOR_TOKEN")
        if supervisor_token:
            return "http://supervisor/core", supervisor_token
        if self.ha_url and self.ha_token:
            return self.ha_url.rstrip("/"), self.ha_token
        return None


@lru_cache
def get_settings() -> Settings:
    _load_home_assistant_options()
    settings = Settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    settings.images_dir.mkdir(exist_ok=True)
    settings.thumbs_dir.mkdir(exist_ok=True)
    settings.uploads_dir.mkdir(exist_ok=True)
    if not settings.secret_key:
        key_file = settings.data_dir / "secret.key"
        if not key_file.exists():
            key_file.write_text(os.urandom(32).hex())
        settings.secret_key = key_file.read_text().strip()
    return settings
