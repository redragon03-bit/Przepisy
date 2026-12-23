"""Nazwy składników: normalizacja i zapis do bazy."""

import json
import logging
import os
import re
import threading

from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import fold
from ..models import Ingredient, RecipeIngredient, ShoppingItem

log = logging.getLogger(__name__)


def normalize_name(name: str) -> str:
    """'  Mąka  Pszenna ' -> 'mąka pszenna'."""
    return re.sub(r"\s+", " ", name).strip().lower()


def get_or_create_ingredient(db: Session, name: str, is_staple: bool = False) -> Ingredient:
    """Zwraca składnik o tej nazwie; tworzy go, jeśli jeszcze nie istnieje.

    `is_staple` jest brane pod uwagę tylko przy tworzeniu nowego składnika.
    """
    name = normalize_name(name) or "inne"
    ingredient = db.query(Ingredient).filter_by(name=name).one_or_none()
    if ingredient is None:
        ingredient = Ingredient(name=name, is_staple=is_staple)
        db.add(ingredient)
        db.flush()  # nadaje id, żeby kolejne zapytania widziały nowy składnik
    return ingredient


# Używane, gdy nie ma AI: próbujemy wyciąć ilość i jednostkę z linijki,
# np. "2 cups flour, sifted" -> "flour". To tylko przybliżenie.
_QUANTITY = r"[\d\s/.,½¼¾⅓⅔⅛-]+"
_UNITS = (
    r"(g|kg|dag|ml|l|szt\.?|sztuki?|łyżki?|łyżeczki?|łyżek|łyżeczek|szklanki?|szklanek|"
    r"szczypt[aey]?|garść|ząbki?|ząbków|plaster(?:ki|ków)?|opakowani[ae]|"
    r"cups?|tbsp|tsp|tablespoons?|teaspoons?|oz|ounces?|lbs?|pounds?|pinch|cloves?|grams?)\b\.?"
)


def guess_ingredient_name(line: str) -> str:
    text = line.lower()
    text = re.sub(r"\(.*?\)", " ", text)  # usuń nawiasy
    text = text.split(",")[0]  # "mąka, przesiana" -> "mąka"
    text = re.sub(rf"^\s*{_QUANTITY}", " ", text)
    text = re.sub(rf"^\s*{_UNITS}", " ", text)
    text = re.sub(r"^\s*(of|z)\s+", " ", text)
    return normalize_name(text) or normalize_name(line)


# Ilość na końcu linijki dopisanej ręcznie: "mleko 2 l", "jajka 10 szt.", "ser x2"
_TRAILING_QUANTITY = re.compile(rf"\s+(x\s*\d+|{_QUANTITY}\s*(?:{_UNITS})?)\s*$")


def product_name(text: str) -> str:
    """Nazwa produktu z pozycji listy zakupów: '2 l mleka' -> 'mleka', 'mleko 2 l' -> 'mleko'."""
    name = guess_ingredient_name(text)
    return normalize_name(_TRAILING_QUANTITY.sub("", name)) or name


def find_ingredient(db: Session, name: str) -> Ingredient | None:
    """Istniejący składnik o tej nazwie albo o tej samej nazwie w innej formie ('mleka' -> 'mleko')."""
    name = normalize_name(name)
    if not name:
        return None
    exact = db.query(Ingredient).filter_by(name=name).one_or_none()
    if exact is not None:
        return exact
    # Wstępne sito: wspólny początek któregoś wyrazu (szyk bywa różny: 'kurczak piersi' i 'pierś z kurczaka')
    starts = {w[:3] for w in _words(name)}
    candidates = [i for i in db.query(Ingredient).all() if starts & {w[:3] for w in _words(i.name)}]
    return next((i for i in sorted(candidates, key=lambda i: i.id) if similar(name, i.name)), None)


# Inne produkty, które różnią się od podstawowego tylko końcówką: "cukierki" to nie "cukier", "oliwki"
# to nie "oliwa". Początki wyrazów bez ogonków; formy jednego produktu w jednej grupie.
# Ta sama lista jest w aplikacji (similar.ts: OTHER_PRODUCTS).
_OTHER_PRODUCTS = [
    ("cukierk", "cukierek"), ("oliwk", "oliwek"), ("olejek", "olejk"), ("kaszank", "kaszanek"),
    ("kaszk", "kaszek"), ("fasolk", "fasolek"), ("smietank", "smietanek"), ("salatk", "salatek"),
    ("ciastk", "ciastek"), ("czekoladk", "czekoladek"), ("herbatnik",), ("makaronik",),
    ("pasztecik",),
]


def _other_product(word: str) -> int | None:
    return next((i for i, starts in enumerate(_OTHER_PRODUCTS) if word.startswith(starts)), None)


def similar_word(a: str, b: str) -> bool:
    """Ten sam wyraz w innej formie: 'pomidor' i 'pomidory', 'jajko' i 'jajka' (bez ogonków)."""
    if a == b:
        return True
    return _other_product(a) == _other_product(b) and _same_start(a, b)


def _same_start(a: str, b: str) -> bool:
    common = 0
    while common < min(len(a), len(b)) and a[common] == b[common]:
        common += 1
    return common >= 4 and common >= min(len(a), len(b)) - 1 and max(len(a), len(b)) - common <= 3


# Krótkie wyrazy, które nie zmieniają produktu: "pierś z kurczaka" = "pierś kurczaka"
_FILLER = {"z", "ze", "do", "w", "we", "na", "i", "o", "od", "dla", "bez"}


def _words(name: str) -> list[str]:
    return [w for w in re.split(r"[^a-z0-9]+", fold(name)) if w and w not in _FILLER]


def similar(a: str, b: str) -> bool:
    """Czy dwie nazwy składników to prawdopodobnie ten sam produkt (do potwierdzenia przez użytkownika).

    Odmiana i szyk wyrazów się nie liczą: 'kurczak piersi' i 'pierś z kurczaka' to to samo.
    """
    words_a, words_b = _words(a), _words(b)
    if not words_a or len(words_a) != len(words_b):
        return False
    left = list(words_b)
    for word in words_a:
        match = next((other for other in left if similar_word(word, other)), None)
        if match is None:
            return False
        left.remove(match)
    return True


def only_inflection(a: str, b: str) -> bool:
    """Te same wyrazy w tej samej kolejności, różni się tylko końcówka: 'mleko' i 'mleka'.

    Inny szyk ('kurczak piersi' i 'pierś z kurczaka') to nie tylko odmiana.
    """
    words_a, words_b = _words(a), _words(b)
    if not words_a or len(words_a) != len(words_b):
        return False
    return all(similar_word(x, y) for x, y in zip(words_a, words_b, strict=True))


def group_similar(names: list[str]) -> list[list[str]]:
    """Grupy podobnych nazw, np. [['pomidor', 'pomidory']]. Grupy jednoelementowe pomijamy."""
    groups: list[list[str]] = []
    for name in names:
        group = next((g for g in groups if any(similar(name, other) for other in g)), None)
        if group is None:
            groups.append([name])
        else:
            group.append(name)
    return [g for g in groups if len(g) > 1]


def same_product(a: str, b: str) -> bool:
    """Czy wolno zaproponować połączenie dwóch nazw (np. z podpowiedzi AI).

    Ta sama nazwa w innej formie albo szyku - tak. Synonim bez wspólnego wyrazu
    ('ziemniak' i 'kartofel') - tak. Wspólny wyraz z innym dopiskiem ('twaróg' i
    'twaróg chudy', 'twaróg chudy' i 'twaróg półtłusty') - nie, to różne produkty.
    """
    if similar(a, b):
        return True
    words_a, words_b = _words(a), _words(b)
    # _same_start, nie similar_word: "fasola" i "fasolka" to różne produkty, a nie synonimy
    return not any(x == y or _same_start(x, y) for x in words_a for y in words_b)


def split_different(group: list[str]) -> list[list[str]]:
    """Dzieli grupę na podgrupy, w których każda para to ten sam produkt; jednoelementowe pomijamy."""
    parts: list[list[str]] = []
    for name in group:
        part = next((p for p in parts if all(same_product(name, other) for other in p)), None)
        if part is None:
            parts.append([name])
        else:
            part.append(name)
    return [p for p in parts if len(p) > 1]


# Pary nazw, które Darek oznaczył w Porządkach jako różne produkty („To różne produkty”).
# Plik w katalogu danych (jak appearance.json): bez zmiany schematu bazy, trafia do kopii dodatku.
def _different_file():
    return get_settings().data_dir / "rozne_skladniki.json"


def different_pairs() -> set[frozenset[str]]:
    try:
        pairs = json.loads(_different_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return set()
    return {frozenset(p) for p in pairs if isinstance(p, list) and len(p) == 2}


_different_lock = threading.Lock()


def mark_different(names: list[str]) -> None:
    """Zapamiętuje, że każda para z `names` to różne produkty. Błąd zapisu zgłasza wyjątkiem
    (OSError), żeby aplikacja nie udawała, że zapamiętała wybór."""
    unique = [n for n in dict.fromkeys(names) if n]
    with _different_lock:  # dwa szybkie stuknięcia nie nadpiszą sobie nawzajem pliku
        pairs = different_pairs()
        pairs |= {frozenset((a, b)) for i, a in enumerate(unique) for b in unique[i + 1:]}
        data = sorted(sorted(p) for p in pairs)
        target = _different_file()
        # Zapis przez plik tymczasowy: równoległy odczyt nie trafi na pół zapisany plik
        temp = target.with_suffix(".tmp")
        temp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(temp, target)


def split_marked_different(groups: list[list[str]]) -> list[list[str]]:
    """Rozdziela grupy podobnych nazw tak, żeby oznaczone jako różne nie były razem.
    Nazwa trafia do podgrupy z inną formą tego samego wyrazu („bataty” do „batat”), a gdy
    takiej nie ma - do najmniejszej (synonim „kartofel” do samotnego „ziemniaka”, a nie do
    gotowej grupy odmian innego słowa)."""
    pairs = different_pairs()
    if not pairs:
        return groups
    result: list[list[str]] = []
    for group in groups:
        parts: list[list[str]] = []
        for name in group:
            allowed = [p for p in parts if all(frozenset((name, o)) not in pairs for o in p)]
            best = max(allowed, key=lambda p: (sum(similar(name, o) for o in p), -len(p)), default=None)
            if best is None:
                parts.append([name])
            else:
                best.append(name)
        result += [p for p in parts if len(p) > 1]
    return result


def merge_ingredients(db: Session, keep: Ingredient, others: list[Ingredient]) -> None:
    """Łączy składniki: przepisy, lista zakupów i spiżarnia używają odtąd tylko `keep`."""
    for other in others:
        if other.id == keep.id:
            continue
        db.query(RecipeIngredient).filter_by(ingredient_id=other.id).update({"ingredient_id": keep.id})
        db.query(ShoppingItem).filter_by(name=other.name).update({"name": keep.name})
        keep.is_staple = keep.is_staple or other.is_staple
        from .kitchen import merge_member_pantry  # tu, bo kitchen importuje ten moduł

        merge_member_pantry(db, keep, other)
        if other.in_pantry:
            keep.in_pantry = True
            if other.pantry_expires and (keep.pantry_expires is None or other.pantry_expires < keep.pantry_expires):
                keep.pantry_expires = other.pantry_expires
        db.delete(other)
    db.flush()
