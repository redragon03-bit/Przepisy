"""Lista zakupów: dodawanie składników z przepisów (z łączeniem) i lista w Home Assistant.

Pozycje wysłane do HA pamiętają swój tekst w HA (ShoppingItem.ha_text). Dzięki temu
lista w aplikacji i w HA zgadza się w obie strony: odhaczone w HA jest odhaczone tutaj,
odhaczone tutaj - w HA, a dopisane w HA (np. głosem przez Assist) pojawia się w aplikacji.
"""

import logging
import re
from datetime import date, timedelta

import httpx
from sqlalchemy.orm import Session

from ..auth import CurrentUser, owned
from ..config import get_settings
from ..database import fold
from ..models import Ingredient, MealPlanEntry, Recipe, ShoppingItem
from . import kitchen, usage
from .aisles import OTHER, aisle
from .ingredients import find_ingredient, product_name, similar
from .kitchen import OWNER
from .matching import in_stock, same_product

log = logging.getLogger(__name__)


class ShoppingError(Exception):
    """Komunikat pokazywany użytkownikowi."""


def format_amount(amount: float) -> str:
    """1.5 -> '1,5', 200.0 -> '200', 0.333 -> '0,33'."""
    if amount >= 10:
        amount = round(amount)
    text = f"{amount:.2f}".rstrip("0").rstrip(".")
    return text.replace(".", ",")


_FRACTIONS = {"½": 1 / 2, "⅓": 1 / 3, "⅔": 2 / 3, "¼": 1 / 4, "¾": 3 / 4, "⅛": 1 / 8}
_NICE_FRACTIONS = [(1 / 4, "¼"), (1 / 3, "⅓"), (1 / 2, "½"), (2 / 3, "⅔"), (3 / 4, "¾")]
# Jedna ilość: "1 1/2", "1/2", "1½", "½", "1,5", "200"; zakres: "2-3".
# Ta sama logika co frontend/src/lib/scale.ts.
_QUANTITY = r"(?:\d+\s+\d+/\d+|\d+/\d+|\d*[½⅓⅔¼¾⅛]|\d+(?:[.,]\d+)?)"
_QUANTITY_RANGE = re.compile(rf"(?<![\d/.,½⅓⅔¼¾⅛])({_QUANTITY})(?:(\s*[-–]\s*)({_QUANTITY}))?")
# Po tych jednostkach ilość zostaje dziesiętna: "1,5 kg", nie "1 ½ kg"
_METRIC = re.compile(r"\s*(kg|dag|g|ml|l)(?![^\W\d_])")


def parse_quantity(text: str) -> float:
    """'1 1/2' -> 1.5, '½' -> 0.5, '1,5' -> 1.5."""
    text = text.strip()
    if mixed := re.fullmatch(r"(\d+)\s+(\d+)/(\d+)", text):
        return int(mixed[1]) + int(mixed[2]) / int(mixed[3])
    if fraction := re.fullmatch(r"(\d+)/(\d+)", text):
        return int(fraction[1]) / int(fraction[2])
    if unicode := re.fullmatch(r"(\d*)([½⅓⅔¼¾⅛])", text):
        return int(unicode[1] or 0) + _FRACTIONS[unicode[2]]
    return float(text.replace(",", "."))


def format_kitchen_amount(amount: float) -> str:
    """1.5 -> '1 ½', 0.25 -> '¼'; gdy nie pasuje żaden ładny ułamek - jak format_amount."""
    if amount >= 10:
        return format_amount(amount)
    whole = int(amount)
    rest = amount - whole
    if rest < 0.01:
        return str(whole)
    nice = next((symbol for value, symbol in _NICE_FRACTIONS if abs(rest - value) < 0.02), None)
    if nice is None:
        return format_amount(amount)
    return f"{whole} {nice}" if whole else nice


def scale_text(text: str, amount: float | None, factor: float) -> str:
    """Przelicza ilość w linijce, np. ('200 g mąki', 200, 1.5) -> '300 g mąki'.

    Zmieniamy tylko pierwszą ilość (albo zakres "2-3") i tylko gdy to ta sama ilość co `amount`
    (żeby nie zepsuć np. "jajka rozmiar L, 2 sztuki" w nietypowym zapisie). Bez `amount`
    zmieniamy ilość na początku linijki - tak samo jak frontend (scaleText).
    """
    if factor == 1:
        return text
    match = _QUANTITY_RANGE.search(text)
    if amount is None:
        # Bez ilości (przepis wpisany ręcznie) zmieniamy tylko ilość na początku linijki
        if not match or text[:match.start()].strip():
            return text
    elif not match or abs(parse_quantity(match[1]) - amount) >= 0.01:
        return f"{text} (×{format_amount(factor)})"
    after = text[match.end():]
    fmt = format_amount if _METRIC.match(after) else format_kitchen_amount
    scaled = fmt(parse_quantity(match[1]) * factor)
    if match[3]:
        scaled += match[2] + fmt(parse_quantity(match[3]) * factor)
    return text[:match.start()] + scaled + after


# Jednostki sprowadzane do wspólnej przy łączeniu pozycji: "0,5 kg" + "200 g" = "700 g"
_TO_BASE = {"kg": ("g", 1000), "dag": ("g", 10), "g": ("g", 1), "l": ("ml", 1000), "ml": ("ml", 1)}


def _base(amount: float | None, unit: str) -> tuple[float | None, str]:
    base_unit, multiplier = _TO_BASE.get(unit.strip().lower().rstrip("."), (unit, 1))
    return (amount * multiplier if amount is not None else None), base_unit


def _merged_text(item: ShoppingItem) -> str:
    amount, unit = item.amount, item.unit
    if unit in ("g", "ml") and amount is not None and amount >= 1000:
        amount, unit = amount / 1000, {"g": "kg", "ml": "l"}[unit]
    return f"{format_amount(amount)} {unit} {item.name}".replace("  ", " ")


def parse_servings(servings: str) -> int | None:
    """'4 porcje' -> 4, 'na 6 osób' -> 6, '' -> None (jak parseServings we frontendzie)."""
    match = re.search(r"\d+", servings or "")
    return int(match.group()) if match and int(match.group()) > 0 else None


def plan_factor(entry: MealPlanEntry) -> float:
    """Mnożnik ilości dla dania z planu: porcje w planie / porcje w przepisie."""
    base = parse_servings(entry.recipe.servings)
    return entry.servings / base if entry.servings and base else 1


def pantry_name(db: Session, item: ShoppingItem) -> str | None:
    """Pod jaką nazwą pozycja listy zakupów trafia do spiżarni; None = to nie jedzenie.

    Pozycje z przepisów mają nazwę składnika. Dopisane ręcznie ("mleko 2 l") sprowadzamy do
    nazwy produktu i do istniejącego składnika ("2 l mleka" -> "mleko"). Rzeczy z działu
    "Chemia i dom" pomijamy, a nieznane z działu "Inne" - też (to może być np. baterie).
    """
    if item.name and item.recipes:
        return item.name
    # Z promocji nazwa to składnik albo nazwa produktu (np. pieluchy) - sprawdzamy jak wpisane ręcznie
    name = item.name or product_name(item.text)
    known = find_ingredient(db, name)
    if known is not None:
        name = known.name
    shelf = aisle(name)
    if shelf == "Chemia i dom" or (shelf == OTHER and known is None):
        return None
    return name


def bought(db: Session, items: list[ShoppingItem], user: CurrentUser = OWNER) -> list[str]:
    """Odhaczone na liście = kupione: produkty trafiają do spiżarni. Zwraca ich nazwy."""
    names = sorted({n for n in (pantry_name(db, i) for i in items) if n})
    kitchen.add_to_pantry(db, user, names, create=True)
    return names


def not_bought(db: Session, items: list[ShoppingItem], user: CurrentUser = OWNER) -> list[str]:
    """Odznaczone albo dopisane do listy = nie ma tego w domu: znika ze spiżarni."""
    names = {n for n in (pantry_name(db, i) for i in items) if n}
    # W spiżarni ten sam produkt mógł trafić pod inną nazwą ('kurczak piersi' / 'pierś z kurczaka')
    names |= {p for p in pantry_names(db, user) if any(similar(p, n) for n in names)}
    return kitchen.remove_from_pantry(db, user, sorted(names))


def pantry_names(db: Session, user: CurrentUser = OWNER) -> list[str]:
    return [name for name, _expires in kitchen.pantry(db, user)]


# Produkt, który trzeba zużyć w ciągu tylu dni, jest "do zużycia najpierw"
USE_FIRST_DAYS = 3


def expiring_names(db: Session, user: CurrentUser = OWNER, days: int = USE_FIRST_DAYS) -> list[str]:
    """Produkty ze spiżarni, którym kończy się termin (najpilniejsze najpierw)."""
    until = date.today() + timedelta(days=days)
    items = [(expires, name) for name, expires in kitchen.pantry(db, user) if expires and expires <= until]
    return [name for _expires, name in sorted(items)]


def pantry_text(db: Session, user: CurrentUser = OWNER) -> str:
    """Spiżarnia dla AI, np. 'jajko, mleko (zużyć do 28.10)'."""
    return ", ".join(
        name + (f" (zużyć do {expires:%d.%m})" if expires else "") for name, expires in kitchen.pantry(db, user)
    ) or "nic"


def add_recipe(db: Session, recipe: Recipe, factor: float = 1, skip_staples: bool = True,
               skipped: list[str] | None = None, user: CurrentUser = OWNER) -> int:
    """Dopisuje składniki przepisu do listy. Zwraca liczbę dodanych/zmienionych pozycji.

    Ten sam składnik w tej samej jednostce (np. "mąka pszenna" w gramach) z kilku
    przepisów łączymy w jedną pozycję i sumujemy ilości.
    Składniki ze spiżarni pomijamy i dopisujemy do listy `skipped` (jeśli podana).
    """
    open_items = db.query(ShoppingItem).filter(ShoppingItem.checked.is_(False),
                                               owned(ShoppingItem.user_id, user)).all()
    pantry = pantry_names(db, user)
    # "sól i pieprz" pomijamy, gdy oba są "Zawsze w domu" (tylko dokładne nazwy: "cukier puder" trafi na listę)
    staples = [i.name for i in db.query(Ingredient).filter(Ingredient.is_staple.is_(True))] if skip_staples else []
    changed = 0
    for line in recipe.ingredients:
        name = line.ingredient.name
        if skip_staples and line.ingredient.is_staple:
            continue
        # "ser" w spiżarni pokrywa "ser żółty" w przepisie, "karkówka" - "karkówkę wieprzową"
        if in_stock(pantry, name, staples):
            if skipped is not None and name not in skipped:
                skipped.append(name)
            continue
        amount = line.amount * factor if line.amount is not None else None
        base_amount, base_unit = _base(amount, line.unit)
        # Pozycji wysłanych już do HA nie zmieniamy - w HA zostałby stary tekst
        same = next((i for i in open_items if i.name == name and _base(i.amount, i.unit)[1] == base_unit
                     and not i.ha_text), None)
        if same is None:
            item = ShoppingItem(name=name, text=scale_text(line.text, line.amount, factor),
                                amount=amount, unit=line.unit, recipes=recipe.title, user_id=user.id)
            db.add(item)
            open_items.append(item)
        else:
            if same.amount is not None and amount is not None:
                same.amount = _base(same.amount, same.unit)[0] + base_amount
                same.unit = base_unit
                same.text = _merged_text(same)
            if recipe.title not in same.recipes.split(", "):
                same.recipes = f"{same.recipes}, {recipe.title}" if same.recipes else recipe.title
        changed += 1
    usage.count("zakupy", changed)
    return changed


def _post(client: httpx.Client, url: str, service: str, data: dict, response: bool = False) -> httpx.Response:
    settings = get_settings()
    result = client.post(f"{url}/api/services/todo/{service}" + ("?return_response" if response else ""),
                         json={"entity_id": settings.ha_todo_entity, **data})
    if result.status_code in (401, 403):
        raise ShoppingError("Home Assistant odrzucił token.")
    if result.status_code >= 400:
        raise ShoppingError(
            f"Home Assistant odpowiedział błędem {result.status_code}. "
            f"Sprawdź, czy istnieje lista {settings.ha_todo_entity}."
            + (f" Odpowiedź HA: {result.text[:200]}" if result.text else "")
        )
    return result


def _ha_client() -> tuple[httpx.Client, str]:
    connection = get_settings().home_assistant
    if connection is None:
        raise ShoppingError("Wysyłka do Home Assistant nie jest skonfigurowana.")
    url, token = connection
    return httpx.Client(timeout=10, headers={"Authorization": f"Bearer {token}"}), url


def send_to_home_assistant(items: list[ShoppingItem]) -> None:
    """Dodaje pozycje do listy "Do zrobienia" w Home Assistant (usługa todo.add_item)."""
    client, url = _ha_client()
    # Wbudowana "Lista zakupów" w HA nie ma opisów pozycji i odrzuca pole description błędem 400,
    # więc przy pierwszym takim błędzie wysyłamy dalej bez opisu
    with_description = True
    try:
        with client:
            for item in items:
                data = {"item": item.text}
                if with_description and item.recipes:
                    try:
                        _post(client, url, "add_item", {**data, "description": f"Do: {item.recipes}"})
                    except ShoppingError:
                        with_description = False
                        _post(client, url, "add_item", data)
                else:
                    _post(client, url, "add_item", data)
                item.ha_text = item.text
    except httpx.HTTPError as exc:
        raise ShoppingError("Nie udało się połączyć z Home Assistant.") from exc


def _same_text(item: ShoppingItem) -> str:
    """Tekst do porównania: bez wielkości liter, ogonków i podwójnych spacji ("Pomelo  żółte" = "pomelo zolte")."""
    return " ".join(fold(item.text).split())


def _label(item: ShoppingItem) -> str:
    """Produkt pozycji: nazwa składnika (z przepisu albo promocji, bez ceny i sklepu) albo tekst."""
    return item.name or item.text


def _absorb(keep: ShoppingItem, dropped: ShoppingItem) -> None:
    """Pozycja, która zostaje, przejmuje od usuwanej przepisy, nazwę składnika i wpis w HA."""
    for title in filter(None, dropped.recipes.split(", ")):
        if title not in keep.recipes.split(", "):
            keep.recipes = f"{keep.recipes}, {title}" if keep.recipes else title
    keep.name = keep.name or dropped.name
    if not keep.ha_text and dropped.ha_text:
        keep.ha_text = dropped.ha_text


def tidy(db: Session, user: CurrentUser = OWNER, added_after: int | None = None, fresh_ids: set[int] | None = None,
         prefer: int | None = None) -> tuple[int, list[tuple[str, str]]]:
    """Porządkuje listę po każdej zmianie (dopisanie ręcznie, z przepisu, planu, promocji, HA, odhaczenie).

    - Dwie pozycje do kupienia o tym samym tekście łączą się w jedną (starsza zostaje i przejmuje
      przepisy, nazwę i wpis w HA). Tylko bez ilości z przepisu: dwa razy "200 g mąki" z przepisów
      to 400 g, nie powtórzenie.
    - Produkt właśnie dopisany do kupienia (pozycje o numerze większym niż `added_after`) znika
      z "Kupione" - nie ma go już w domu. Bez `added_after` (odczyt, odhaczenie) ta reguła nie
      działa: wcześniej dopisany podobny produkt nie może skasować świeżo odhaczonego.
    - Ten sam produkt kupiony dwa razy - zostaje jedna, ostatnio odhaczona pozycja w "Kupione".
    `fresh_ids` dodaje pojedyncze pozycje do "właśnie dopisanych" (np. przemianowana), a `prefer`
    to pozycja, która przy łączeniu kupionych zostaje (właśnie odhaczona).
    Produkty porównuje matching.same_product (ostrzej niż podpowiedź "Połącz" na ekranie).
    Zwraca (liczba usuniętych, zmiany dla HA). Nie zapisuje sesji: zmiany w HA wyślij po commit.
    """
    db.flush()
    items = (db.query(ShoppingItem).filter(owned(ShoppingItem.user_id, user))
             .order_by(ShoppingItem.id).all())
    fresh = {i.id for i in items if added_after is not None and i.id > added_after} | (fresh_ids or set())
    to_buy = [i for i in items if not i.checked]
    bought_items = [i for i in items if i.checked]
    duplicates: list[ShoppingItem] = []
    ha_changes: list[tuple[str, str]] = []

    first_by_text: dict[str, ShoppingItem] = {}
    for item in to_buy:
        if item.amount is not None:
            continue
        keep = first_by_text.setdefault(_same_text(item), item)
        if keep is item:
            continue
        had_ha = bool(keep.ha_text)
        _absorb(keep, item)
        duplicates.append(item)
        # Świeżo dopisane powtórzenie liczy się jak dopisanie tej, która została
        if item.id in fresh:
            fresh.add(keep.id)
        # Oba wpisy w HA: jeden usuwamy. Tylko usuwana była w HA: wpis przeszedł na tę, która zostaje
        if item.ha_text and had_ha:
            ha_changes.append((item.ha_text, "remove"))
    to_buy = [i for i in to_buy if i not in duplicates]
    again = [i for i in to_buy if i.id in fresh]

    kept_bought: list[ShoppingItem] = []
    # Najpierw właśnie odhaczona, potem od najnowszej: przy dwóch takich samych kupionych zostaje ostatnia
    for item in sorted(bought_items, key=lambda i: (i.id != prefer, -i.id)):
        if any(same_product(_label(item), _label(other)) for other in again + kept_bought):
            duplicates.append(item)
            # HA usuwa po nazwie: przy tej samej nazwie co pozycja, która zostaje, wpis w HA zostaje
            if item.ha_text and not any(k.ha_text == item.ha_text for k in to_buy + kept_bought):
                ha_changes.append((item.ha_text, "remove"))
        else:
            kept_bought.append(item)

    for item in duplicates:
        db.delete(item)
    db.flush()
    return len(duplicates), ha_changes


def sync_with_home_assistant(db: Session) -> None:
    """Przenosi zmiany z listy w HA do aplikacji: odhaczenia i nowe pozycje. Nie zapisuje sesji."""
    client, url = _ha_client()
    entity = get_settings().ha_todo_entity
    try:
        with client:
            data = _post(client, url, "get_items", {}, response=True).json()
    except httpx.HTTPError as exc:
        raise ShoppingError("Nie udało się połączyć z Home Assistant.") from exc
    ha_items = data.get("service_response", {}).get(entity, {}).get("items", [])
    status = {}
    for ha_item in ha_items:
        # Ta sama nazwa dwa razy: liczy się nieodhaczona
        if status.get(ha_item["summary"]) != "needs_action":
            status[ha_item["summary"]] = ha_item["status"]
    # Lista w HA to lista właściciela
    items = db.query(ShoppingItem).filter(ShoppingItem.user_id.is_(None)).all()
    checked, unchecked = [], []
    for item in items:
        if item.ha_text and item.ha_text in status:
            done = status[item.ha_text] == "completed"
            if done != item.checked:
                (checked if done else unchecked).append(item)
            item.checked = done
    known = {item.ha_text for item in items if item.ha_text}
    for summary, state in status.items():
        if state == "needs_action" and summary not in known:
            new = ShoppingItem(text=summary, ha_text=summary)
            db.add(new)
            unchecked.append(new)
    # Odhaczone w HA jest w domu, dopisane w HA - nie
    bought(db, checked)
    not_bought(db, unchecked)


def update_in_home_assistant(changes: list[tuple[str, str]]) -> None:
    """Zmiany z aplikacji w HA: [(tekst w HA, "completed" | "needs_action" | "remove")].

    Dodatek, nie podstawa: gdy HA nie odpowiada, lista w aplikacji i tak jest zmieniona.
    """
    if not changes or get_settings().home_assistant is None:
        return
    client, url = _ha_client()
    with client:
        for text, change in changes:
            # Po jednej pozycji: brak jednej w HA (np. usunięta tam ręcznie) nie blokuje reszty
            try:
                if change == "remove":
                    _post(client, url, "remove_item", {"item": text})
                else:
                    _post(client, url, "update_item", {"item": text, "status": change})
            except (httpx.HTTPError, ShoppingError) as exc:
                log.warning("Nie udało się zmienić %r na liście w Home Assistant: %s", text, exc)


def rename_in_home_assistant(old: str, new: str) -> bool:
    """Zmiana tekstu pozycji w HA. False = HA nie odpowiedział albo nie ma tam tej pozycji."""
    if get_settings().home_assistant is None:
        return False
    client, url = _ha_client()
    with client:
        try:
            _post(client, url, "update_item", {"item": old, "rename": new})
        except (httpx.HTTPError, ShoppingError) as exc:
            log.warning("Nie udało się zmienić nazwy %r na liście w Home Assistant: %s", old, exc)
            return False
    return True
