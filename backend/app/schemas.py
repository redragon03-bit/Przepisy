"""Kształt danych wysyłanych i odbieranych przez API (JSON).

To nie są tabele bazy (te są w models.py) - to "umowa" z frontendem.
"""

import re
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel as PydanticModel
from pydantic import ConfigDict, Field, field_validator

from .services.ai import AiRecipe


class BaseModel(PydanticModel):
    # W odpowiedziach serwera pole z wartością domyślną i tak zawsze jest - typy dla
    # frontendu (app/export_types.py) mają je jako wymagane, a w danych wysyłanych do serwera jako opcjonalne
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)


def image_url(filename: str | None) -> str | None:
    return f"/media/{filename}" if filename else None


def thumb_url(filename: str | None) -> str | None:
    """Mała wersja zdjęcia (do listy) - patrz images.thumbnail."""
    return f"/media/thumb/{filename}" if filename else None


class IngredientLine(BaseModel):
    text: str = Field(description="Linijka do wyświetlenia, np. '200 g mąki'")
    name: str = Field(description="Nazwa do wyszukiwania, np. 'mąka pszenna'")
    amount: float | None = None
    unit: str = ""
    original_text: str = ""
    # Sekcja, np. "Krem do omleta" ('' = bez sekcji)
    section: str = ""


class StepOut(BaseModel):
    text: str
    image_url: str | None = None
    section: str = ""


class StepIn(BaseModel):
    text: str
    section: str = ""
    # Nazwa pliku istniejącego obrazka kroku - żeby edycja go nie gubiła
    image: str | None = None


class RecipeSummary(BaseModel):
    id: int
    title: str
    image_url: str | None
    # Miniatura do list (kilka razy mniejszy plik niż image_url)
    thumb_url: str | None
    total_minutes: int | None
    source_type: Literal["url", "image", "text", "manual", "ai"]
    categories: list[str]
    favorite: bool
    rating: int | None
    cooked_count: int
    last_cooked_at: datetime | None
    created_at: datetime


class RecipeStats(BaseModel):
    total: int = Field(description="Wszystkie przepisy")
    uncategorized: int = Field(description="Przepisy bez kategorii")


class VariantRef(BaseModel):
    id: int
    title: str
    # Krótka nazwa wariantu, np. "wege"; pusta dla przepisu głównego
    variant_name: str


class CookLogOut(BaseModel):
    id: int
    cooked_at: datetime
    rating: int | None
    note: str
    image_url: str | None


class RecipeOut(RecipeSummary):
    # Czy zalogowana osoba może zmienić albo usunąć przepis (domownik - tylko swoje)
    can_edit: bool = True
    # Zdjęcie jest za małe i na telefonie wygląda na rozmazane (patrz images.LOW_RES)
    image_low_res: bool = False
    description: str
    servings: str
    prep_minutes: int | None
    cook_minutes: int | None
    source_url: str
    original_language: str
    notes: str
    # Szacunek AI na 1 porcję; None = jeszcze nie policzone
    kcal: int | None
    protein: int | None
    fat: int | None
    carbs: int | None
    ingredients: list[IngredientLine]
    steps: list[StepOut]
    # Surowe nazwy plików obrazków kroków - potrzebne formularzowi edycji
    step_images: list[str | None]
    # Przepis, którego to jest wariant (None = przepis główny)
    variant_of: VariantRef | None
    variant_name: str
    # Warianty tego przepisu (a dla wariantu: pozostałe warianty tego samego przepisu)
    variants: list[VariantRef]
    # Dziennik gotowania, najnowsze najpierw
    cook_log: list[CookLogOut]


class RecipeIn(BaseModel):
    title: str = Field(min_length=1)
    description: str = ""
    servings: str = ""
    prep_minutes: int | None = None
    cook_minutes: int | None = None
    total_minutes: int | None = None
    source_url: str = ""
    notes: str = ""
    ingredients: list[IngredientLine] = []
    steps: list[StepIn] = []
    categories: list[str] = []

    @field_validator("source_url")
    @classmethod
    def _safe_source_url(cls, value: str) -> str:
        """Link do źródła tylko http(s): "javascript:..." albo "data:..." w linku na stronie przepisu
        mogłyby uruchomić kod. Adres bez schematu (www.kwestiasmaku.com/...) dostaje https://,
        a inny tekst (np. "od babci") znika, żeby zapis przepisu się nie wywracał."""
        value = value.strip()
        if not value or re.match(r"https?://", value, re.IGNORECASE):
            return value
        if re.fullmatch(r"[\w-]+(\.[\w-]+)+(/\S*)?", value):
            return "https://" + value
        return ""


class SectionsIn(BaseModel):
    """Składniki i kroki z formularza edycji (także niezapisane) do podziału na sekcje."""

    title: str = ""
    ingredients: list[str]
    steps: list[str]


class SectionsOut(BaseModel):
    """Propozycja AI: nowa kolejność (numery z formularza, od 0) i sekcja na każdej pozycji.
    Każdy numer występuje dokładnie raz, więc nic z formularza nie ginie."""

    ingredient_order: list[int]
    ingredient_sections: list[str]
    step_order: list[int]
    step_sections: list[str]


class RecipePatch(BaseModel):
    """Szybka zmiana pojedynczych pól bez wysyłania całego formularza."""

    favorite: bool | None = None
    rating: int | None = Field(default=None, ge=0, le=5, description="0 = usuń ocenę")
    notes: str | None = None


class SubstituteIn(BaseModel):
    ingredient: str = Field(min_length=1, description="Linijka składnika, którego brakuje")


class SubstituteOut(BaseModel):
    text: str


class VariantIn(BaseModel):
    wish: str = Field(min_length=2, max_length=300, description="Np. 'wersja wege', 'na 8 osób'")


class ShoppingItemOut(BaseModel):
    id: int
    text: str
    recipes: str
    checked: bool
    # Dział sklepu, np. "Warzywa i owoce" (lista jest pogrupowana działami)
    aisle: str
    # Miejsce działu na liście (mniej więcej kolejność w sklepie)
    aisle_order: int
    # Czy pozycja jest też na liście w Home Assistant
    in_ha: bool
    # Promocja na ten produkt, np. "Lidl 2,49 zł"; pusta = brak
    promo: str = ""
    # Najlepsza promocja w każdym sklepie - aplikacja pokazuje pierwszą z wybranych sklepów
    promos: list["PromoHit"] = []


class ShoppingItemIn(BaseModel):
    text: str = Field(min_length=1)


class ShoppingItemPatch(BaseModel):
    checked: bool | None = None
    text: str | None = None


class ShoppingFromRecipe(BaseModel):
    recipe_id: int
    # Mnożnik ilości, np. 0.5 = połowa porcji (patrz przeliczanie porcji)
    factor: float = Field(default=1, gt=0, le=20)
    # Pomija składniki "zawsze w domu" (sól, woda...)
    skip_staples: bool = True


class ShoppingFromPlan(BaseModel):
    start: date
    end: date
    skip_staples: bool = True


class ShoppingResult(BaseModel):
    added: int
    # Składniki pominięte, bo są w spiżarni
    skipped: list[str] = []
    # Ile dań z planu pominięto, bo ich składniki już są na liście
    already: int = 0


class PantryIn(BaseModel):
    names: list[str] = Field(description="Wszystkie produkty, które są teraz w domu")


class PantryItem(BaseModel):
    name: str
    # Do kiedy trzeba zużyć; None = bez terminu
    expires: date | None
    # Dział sklepu, jak na liście zakupów (spiżarnia jest pogrupowana tak samo)
    aisle: str = ""
    aisle_order: int = 0


class PantryNamesIn(BaseModel):
    names: list[str] = Field(description="Produkty do dopisania albo usunięcia ze spiżarni")


class ReceiptLineOut(BaseModel):
    """Produkt odczytany z paragonu, do sprawdzenia przed dodaniem do spiżarni."""

    # Linijka z paragonu, np. "SER GOUDA PLAST 150G"
    raw: str
    # Proponowana nazwa w spiżarni; "" = nie wiadomo, użytkownik wybiera sam
    name: str
    amount: float | None
    unit: str
    # Jedzenie - domyślnie zaznaczone; reszta (chemia, torba) domyślnie odznaczona
    food: bool
    # Sugerowany termin: tyle dni od dziś; None = produkt trwały
    days: int | None
    # Nazwa zapamiętana z wcześniejszego paragonu albo istniejący składnik
    known: bool


class ReceiptScanOut(BaseModel):
    id: int
    status: Literal["running", "done", "failed"]
    error: str
    store: str
    items: list[ReceiptLineOut]


class ReceiptSettingsOut(BaseModel):
    enabled: bool
    used_today: int
    daily_limit: int
    ai_enabled: bool


class ReceiptSettingsIn(BaseModel):
    enabled: bool


class ReceiptApplyLine(BaseModel):
    raw: str = ""
    name: str
    expires: date | None = None


class ReceiptApplyIn(BaseModel):
    store: str = ""
    items: list[ReceiptApplyLine]


class PantryRenameIn(BaseModel):
    name: str
    new_name: str = Field(min_length=1)


class PantryExpiresIn(BaseModel):
    name: str
    expires: date | None


class MealPlanIn(BaseModel):
    day: date
    recipe_id: int


class MealPlanOut(BaseModel):
    id: int
    day: date
    recipe: "RecipeSummary"
    servings: int | None = Field(default=None, description="Na ile porcji gotujemy; None = jak w przepisie")
    base_servings: int | None = Field(default=None, description="Porcje z przepisu (np. 4), None = nie podano")
    in_shopping: bool = False


class MealPlanPatch(BaseModel):
    servings: int = Field(ge=1, le=50)


class PlanSuggestionIn(BaseModel):
    days: list[date] = Field(min_length=1, max_length=14)
    wishes: str = Field(default="", max_length=500, description="Np. 'raz ryba, do 40 minut'")


class PlanSuggestionDay(BaseModel):
    day: date
    recipe: RecipeSummary
    reason: str


class PlanSuggestionOut(BaseModel):
    id: int
    status: Literal["running", "done", "failed"]
    error: str
    text: str
    days: list[PlanSuggestionDay]


class ImageFromUrl(BaseModel):
    url: str


class MoreImageCandidates(BaseModel):
    skip: list[str] = []  # zdjęcia już pokazane
    round: int = Field(1, ge=0, le=50)  # która prośba o "inne"


class LowResRecipe(BaseModel):
    id: int
    title: str
    thumb_url: str | None


class ImageUpgradeProgress(BaseModel):
    running: bool
    done: int
    # Ile zdjęć udało się podmienić na większe
    improved: int
    total: int
    # Ile przepisów nadal ma rozmazane zdjęcie (bez tych, które Darek kazał zostawić)
    low_res: int
    # Ile z nich jeszcze nie sprawdzaliśmy na stronie źródłowej
    unchecked: int
    # Sprawdzone bez skutku: do wyboru podobnego zdjęcia z internetu
    left: list[LowResRecipe]


class ImageSearchProgress(BaseModel):
    running: bool
    done: int
    found: int
    total: int
    # Ile przepisów nadal nie ma zdjęcia
    missing: int


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    text: str
    # Przepis zaproponowany w tej wiadomości (odsyłamy go, żeby AI mogło go zmienić)
    recipe: AiRecipe | None = None


class ChatIn(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1, max_length=40)


class ChatOut(BaseModel):
    text: str
    recipes: list[RecipeSummary]
    new_recipe: AiRecipe | None


class ChatSaveIn(BaseModel):
    recipe: AiRecipe


class CalendarLink(BaseModel):
    path: str


class BackupFile(BaseModel):
    name: str
    size: int
    created_at: datetime


class RestoreResult(BaseModel):
    recipes: int = Field(description="Ile przepisów jest w przywróconej kopii")


class CategoryOut(BaseModel):
    name: str
    recipe_count: int


class AutoCategorizeOut(BaseModel):
    updated: int = Field(description="Ilu przepisom AI przypisało kategorie")
    remaining: int = Field(description="Ile przepisów nadal nie ma kategorii")


class IngredientOut(BaseModel):
    model_config = ConfigDict(from_attributes=True, json_schema_serialization_defaults_required=True)

    id: int
    name: str
    is_staple: bool
    recipe_count: int = 0


class IngredientUpdate(BaseModel):
    is_staple: bool


class StapleIn(BaseModel):
    name: str


class CookRequest(BaseModel):
    ingredients: list[str]
    max_missing: int = Field(default=2, ge=0, le=10)


class CookMatch(BaseModel):
    recipe: RecipeSummary
    have: list[str]
    missing: list[str]
    # Produkty ze spiżarni, którym kończy się termin, a ten przepis je zużywa
    use_first: list[str]


class UrlImportIn(BaseModel):
    url: str
    # True = importuj, nawet jeśli przepis z tego linku już jest w bazie
    force: bool = False


class TextImportIn(BaseModel):
    text: str = Field(min_length=10, max_length=50_000, description="Tekst przepisu")


class ImportJobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True, json_schema_serialization_defaults_required=True)

    id: int
    kind: Literal["url", "image", "text"]
    source: str
    # "duplicate" = link już był w bazie (recipe_id wskazuje ten przepis)
    status: Literal["pending", "running", "done", "failed", "duplicate"]
    error: str
    recipe_id: int | None
    recipe_count: int
    created_at: datetime
    # Nazwa i miniatura zaimportowanego przepisu (lista "Ostatnie importy"), "" gdy brak
    recipe_title: str = ""
    recipe_thumb: str = ""


class LoginIn(BaseModel):
    # Nazwa konta; puste albo nazwa właściciela + hasło z opcji dodatku = właściciel
    name: str = ""
    password: str


class AuthStatus(BaseModel):
    authenticated: bool
    auth_required: bool
    ai_enabled: bool
    # Pierwszy pytany AI: "anthropic", "gemini", "xai", "groq", "mistral" albo None (AI wyłączone)
    ai_provider: str | None
    # Wszystkie AI z kluczem, w kolejności pytania (kolejne są zapasem)
    ai_providers: list[str]
    # Ile kluczy Gemini podano (kolejne są używane, gdy poprzedni wyczerpie limit)
    gemini_keys: int = 0
    # Czy lista zakupów może być wysłana do Home Assistant
    ha_enabled: bool
    # Czy koniec minutnika przychodzi jako powiadomienie z Home Assistant (opcja ha_notify)
    notify_enabled: bool = False
    # Kto jest zalogowany: nazwa konta i czy to właściciel (domownik nie widzi kopii, HA ani kont)
    user_name: str = ""
    is_owner: bool = True
    # Numer konta domownika (None = właściciel albo nikt). Telefon po nim poznaje, czyje dane
    # ma w pamięci - nazwa konta może się zmienić.
    user_id: int | None = None


class TimerIn(BaseModel):
    id: int = Field(description="Numer minutnika nadany przez telefon")
    label: str = Field(max_length=300)
    seconds: int = Field(ge=1, le=24 * 3600)


class PrepReminderIn(BaseModel):
    enabled: bool


class PrepReminderOut(BaseModel):
    enabled: bool
    # False, gdy powiadomienia z Home Assistant są wyłączone (brak opcji ha_notify)
    available: bool


class AppearanceIn(BaseModel):
    """Skala wyglądu z telefonu (Ustawienia → Wygląd): grupa -> procent, np. {"title": 95}."""

    scales: dict[str, int] = Field(description="Procent dla każdej grupy, 50-200")
    device: str = Field(default="", max_length=200, description="Ekran, np. 'iPhone 428×926 @3'")


class AppearanceOut(AppearanceIn):
    user: str
    saved_at: datetime


class DuplicateGroup(BaseModel):
    keep: str = Field(description="Nazwa, która zostanie (najczęściej używana)")
    others: list[str] = Field(description="Nazwy do połączenia z `keep`")
    recipe_count: int = Field(description="W ilu przepisach występują wszystkie razem")
    counts: dict[str, int] = Field(default_factory=dict, description="W ilu przepisach jest każda z nazw")


class MergeIn(BaseModel):
    keep: str
    others: list[str] = Field(min_length=1)


class DifferentIn(BaseModel):
    # Nazwy z karty „Znajdź podwójne składniki”, które Darek uznał za różne produkty
    names: list[Annotated[str, Field(min_length=1, max_length=200)]] = Field(min_length=2, max_length=100)


class PromotionOut(BaseModel):
    id: int
    store: str
    name: str
    # "jedzenie", "dziecko" (pieluchy) albo "czystosc" (środki czystości)
    category: str
    ingredient: str
    price: str
    note: str
    # Rabat w procentach, 0 = nie wiadomo
    discount: int
    # Dział sklepu jak na liście zakupów, np. "Mięso i ryby", i jego miejsce w kolejności
    aisle: str
    aisle_order: int
    # Wycinek produktu z gazetki albo "" (wtedy ekran pokazuje ikonkę działu)
    image_url: str
    # Klucz do ulubionych: składnik ("herbata") albo nazwa produktu spoza jedzenia
    key: str
    # Pasuje do ulubionego (ta sama rzecz, każda marka: "herbata" ~ "herbata zielona")
    favorite: bool
    leaflet: str
    valid_from: date | None
    valid_to: date | None


class PromoLeafletOut(BaseModel):
    store: str
    title: str
    url: str
    valid_from: date | None
    valid_to: date | None
    status: Literal["done", "failed"]
    error: str
    count: int


class PromoStatus(BaseModel):
    # Sieci z ustawień (puste = promocje wyłączone)
    stores: list[str]
    running: bool
    # Co teraz czytamy, np. "Biedronka: Od poniedziałku (3/9)"
    progress: str
    last_check: datetime | None
    errors: list[str]
    leaflets: list[PromoLeafletOut]


class PromoHit(BaseModel):
    ingredient: str
    store: str
    label: str = Field(description="Np. 'Lidl 2,49 zł'")


ShoppingItemOut.model_rebuild()  # lista promocji (PromoHit) jest zdefiniowana niżej


class PromoRecipe(BaseModel):
    recipe: RecipeSummary
    # Składniki tego przepisu, które są w promocji
    promos: list[PromoHit]


class PromoIdeasIn(BaseModel):
    wishes: str = ""
    # Tylko produkty z tych sieci; pusta = ze wszystkich
    stores: list[str] = []


class PromoIdeasOut(BaseModel):
    id: int
    status: Literal["running", "done", "failed"]
    error: str
    text: str
    recipes: list[AiRecipe]


class AccountOut(BaseModel):
    """Konto w Ustawieniach → Konta. id None = właściciel."""

    id: int | None
    name: str
    is_owner: bool


class AccountIn(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=4, max_length=200)


class AccountPatch(BaseModel):
    """Nowa nazwa albo nowe hasło (puste pola zostają bez zmian)."""

    name: str | None = Field(default=None, max_length=50)
    password: str | None = Field(default=None, max_length=200)


class OwnPasswordIn(BaseModel):
    old_password: str
    new_password: str = Field(min_length=4, max_length=200)


class StatCount(BaseModel):
    """Jedna pozycja statystyk, np. ekran "Czat" i ile razy na nim był(a)."""

    key: str
    label: str
    count: int


class AiProviderStat(BaseModel):
    provider: str = Field(description='Np. "Gemini (klucz 2)", "Groq"')
    calls: int = Field(description="Udane odpowiedzi")
    failures: int = Field(description="Błędy - wtedy aplikacja pytała następne AI")
    rate_limited: int = Field(description="Ile razy AI odpowiedziało: wyczerpany limit (429)")
    tokens_in: int
    tokens_out: int


class TopRecipe(BaseModel):
    id: int
    title: str
    count: int


class AccountStats(BaseModel):
    """Statystyki jednej osoby; account 0 = właściciel, -1 = aplikacja w tle."""

    account: int
    name: str
    active_days: int
    minutes: int
    last_seen: datetime | None
    recipes_added: int
    recipes_by_source: list[StatCount]
    cooked: int
    top_cooked: list[TopRecipe]
    ai_calls: int
    ai_failures: int
    ai_rate_limited: int
    ai_tokens: int
    ai_features: list[StatCount]
    ai_providers: list[AiProviderStat]
    screens: list[StatCount]
    shopping_added: int
    plan_days: int


class UsageStats(BaseModel):
    days: int = Field(description="Okres: 7, 30 albo 0 = całość")
    since: date | None
    tracking_since: date | None = Field(description="Od kiedy aplikacja liczy czas, ekrany i AI")
    accounts: list[AccountStats]
