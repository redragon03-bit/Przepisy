"""'Co mogę ugotować?' - dopasowanie przepisów do składników, które masz.

Dla każdego przepisu liczymy, których jego składników brakuje.
Składniki podstawowe (is_staple, np. sól) pomijamy. Przepisy z mniejszą
liczbą braków są wyżej.
"""

import re
from dataclasses import dataclass

from sqlalchemy.orm import Session, selectinload

from ..database import fold
from ..models import Ingredient, Recipe, RecipeIngredient
from .ingredients import normalize_name, similar_word


@dataclass
class Match:
    recipe: Recipe
    have: list[str]
    missing: list[str]
    use_first: list[str]


# Krótkie wyrazy i jednostki, które nie zmieniają produktu (jak productWords w similar.ts)
_FILLER = {"z", "ze", "do", "w", "we", "na", "i", "o", "od", "dla", "bez"}
_UNITS = {"g", "kg", "dag", "ml", "l", "szt", "sztuk", "sztuki", "sztuka", "op", "opak", "opakowanie",
          "opakowania", "x"}
# Zdrobnienie albo przymiotnik to inny produkt: "oliwa"/"oliwki", "olej"/"olejek", "cukier"/"cukierki",
# "kasza"/"kaszanka", "pomidor"/"pomidorowy"
_OTHER_PRODUCT = re.compile(r"^(e?k|ank|ecz|ow[aeyo]|owej|owego|owych|sk|ck)")


# Rodzaj produktu przed marką albo odmianą: "serek almette", "ser feta", "jogurt skyr", "ryż basmati"
_KINDS = {"ser", "sera", "serek", "serka", "serki", "jogurt", "jogurtu", "makaron", "makaronu", "kasza", "kaszy",
          "ryz", "ryzu", "maka", "maki", "piwo", "piwa", "wino", "wina"}


def product_words(text: str) -> list[str]:
    text = re.sub(r"\(.*?\)", " ", fold(text))
    return [w for w in re.split(r"[^a-z0-9]+", text)
            if w and w not in _FILLER and w not in _UNITS and not w[0].isdigit() and not re.fullmatch(r"x\d+", w)]


def same_word(a: str, b: str) -> bool:
    """Ten sam wyraz w innej formie ('karkówka'/'karkówki', 'czosnek'/'czosnku', 'ser'/'sera'), ale nie
    zdrobnienie ani przymiotnik ('oliwa'/'oliwki', 'pomidor'/'pomidorowy'). Tak samo w aplikacji (similar.ts)."""
    if a == b or _short_form(a, b):
        return True
    return _forms_match(a, b) or _forms_match(_fleeting(a), _fleeting(b))


def _forms_match(a: str, b: str) -> bool:
    if a == b:
        return True
    if not similar_word(a, b):
        return False
    common = 0
    while common < min(len(a), len(b)) and a[common] == b[common]:
        common += 1
    rest_a, rest_b = a[common:], b[common:]
    for rest, other in ((rest_a, rest_b), (rest_b, rest_a)):
        if _OTHER_PRODUCT.match(rest) and "k" not in other:
            return False
    return True


def _fleeting(word: str) -> str:
    """Ruchome 'e': 'czosnek' -> 'czosnk' (jak w 'czosnku'), 'jajek' -> 'jajk' (jak w 'jajka')."""
    return re.sub(r"([^aeiouy])e([kc])$", r"\1\2", word)


# Po zdjęciu ogonków "mak" i "mąka" mają tę samą podstawę - łączymy tylko formy jednego wyrazu
_AMBIGUOUS = {"mak": [{"maka", "maki", "make"}, {"mak", "maku"}]}


def _short_form(a: str, b: str) -> bool:
    """Krótkie wyrazy różniące się samą końcówką: 'ser'/'sera', 'mąka'/'mąki', 'sól'/'soli', 'feta'/'fety'."""
    base_a, base_b = re.sub(r"[aeiouy]$", "", a), re.sub(r"[aeiouy]$", "", b)
    if base_a != base_b or len(base_a) < 3:
        return False
    groups = _AMBIGUOUS.get(base_a)
    return any(a in forms and b in forms for forms in groups) if groups else True


def same_product(a: str, b: str) -> bool:
    """Czy dwie pozycje listy zakupów to ten sam produkt: 'Pomelo żółte' i '2 pomelo żółte',
    'mleko' i '2 l mleka'. Bez zdrobnień i przymiotników ('oliwa'/'oliwki'), a dopisek w nawiasie
    się liczy ('wino (białe)' to nie 'wino (czerwone)'). Do łączenia bez pytania - ostrzej niż similar()."""
    words_a = [w for w in re.split(r"[^a-z0-9]+", fold(a))
               if w and w not in _FILLER and w not in _UNITS and not w[0].isdigit() and not re.fullmatch(r"x\d+", w)]
    words_b = [w for w in re.split(r"[^a-z0-9]+", fold(b))
               if w and w not in _FILLER and w not in _UNITS and not w[0].isdigit() and not re.fullmatch(r"x\d+", w)]
    if not words_a or len(words_a) != len(words_b):
        return False
    left = list(words_b)
    for word in words_a:
        match = next((other for other in left if same_word(word, other)), None)
        if match is None:
            return False
        left.remove(match)
    return True


def covers(have: str, needed: str) -> bool:
    """Czy produkt ze spiżarni wystarczy na składnik przepisu.

    Pierwszy wyraz (sam produkt) ten sam, a pozostałe wyrazy z `have` są gdzieś w `needed`:
    'ser' pokrywa 'ser żółty', 'karkówka' pokrywa 'karkówki wieprzowej' (odmiana się nie liczy).
    Ale 'ser' nie pokrywa 'serek', 'oliwa' - 'oliwek', a 'papryka słodka' - 'papryki'.
    Tak samo w aplikacji (similar.ts: covers).
    """
    if needed == have:
        return True
    # "śmietana 18%" nie wystarczy na "śmietanę 30%" (bez procentów po którejś stronie - wystarczy)
    percent_have, percent_needed = _percents(have), _percents(needed)
    if percent_have and percent_needed and not percent_have & percent_needed:
        return False
    general, specific = product_words(have), product_words(needed)
    if _contains(general, specific):
        return True
    # "almette" w domu pokrywa "serek almette", "feta" - "ser feta", "spaghetti" - "makaron spaghetti"
    # ale nie "sos do spaghetti" ani "makaron do rosołu" - tam po rodzaju stoi "do"/"z"
    raw = [w for w in re.split(r"[^a-z0-9]+", re.sub(r"\(.*?\)", " ", fold(needed)))
           if w and w not in _UNITS and not w[0].isdigit()]
    return (len(specific) > 1 and specific[0] in _KINDS and len(raw) > 1 and raw[1] not in _FILLER
            and _contains(general, specific[1:]))


def _percents(text: str) -> set[float]:
    """'30%' -> {30}, '3,2%' -> {3.2}, '12-18%' -> {12, 18}."""
    found = re.findall(r"(\d+(?:[.,]\d+)?)(?:\s*[-–]\s*(\d+(?:[.,]\d+)?))?\s*%", text)
    return {float(n.replace(",", ".")) for pair in found for n in pair if n}


def _contains(general: list[str], specific: list[str]) -> bool:
    if not general or not specific or not same_word(general[0], specific[0]):
        return False
    left = specific[1:]
    for word in general[1:]:
        match = next((other for other in left if same_word(word, other)), None)
        if match is None:
            return False
        left.remove(match)
    return True


def _part_in_stock(haves: list[str], exact: set[str], part: str) -> bool:
    """Jeden człon składnika; 'masło lub margaryna' wystarczy jedno."""
    for option in re.split(r"\s+(?:lub|albo)\s+|\s*/\s*", part):
        option = option.strip()
        if option and (fold(option) in exact or any(covers(have, option) for have in haves)):
            return True
    return False


# Dopisek po przecinku, a nie osobny produkt: "cebula, posiekana", "papryka czerwona, żółta" -
# same przymiotniki i imiesłowy (jak isDescription w similar.ts)
_DESCRIPTION = re.compile(r"(?:[oa]n|[eiy]t|lt|rt|ow|ial)[aeyi]$")
# Rzeczowniki z taką samą końcówką
_NOT_DESCRIPTION = {"smietana", "mieta", "tarta"}


def _is_description(part: str) -> bool:
    words = product_words(part)
    return bool(words) and all(_DESCRIPTION.search(w) and w not in _NOT_DESCRIPTION for w in words)


def in_stock(haves: list[str], needed: str, staples: list[str] = ()) -> bool:
    """Czy w domu jest wszystko na składnik: 'sól i pieprz' (albo 'sól, pieprz') wymaga obu.

    `staples` ("Zawsze w domu") liczą się tylko dokładnie: 'cukier' nie pokrywa 'cukru pudru'.
    Tak samo w aplikacji (similar.ts: inStock).
    """
    exact = {fold(s) for s in staples}
    if fold(needed) in exact:
        return True
    # Przecinek dziesiętny ("mleko 3,2%") niczego nie dzieli, a dopisek po przecinku ("cebula, posiekana") się nie liczy
    split = re.split(r"\s*,(?!\d)\s*|\s+(?:i|oraz)\s+", re.sub(r"\(.*?\)", " ", needed), flags=re.I)
    parts = [p for i, p in enumerate(split) if p.strip() and not (i > 0 and _is_description(p))]
    if len(parts) > 1:
        return all(_part_in_stock(haves, exact, part) for part in parts)
    return _part_in_stock(haves, exact, parts[0] if len(parts) == 1 else needed)


def find_recipes(db: Session, have_names: list[str], max_missing: int = 2,
                 use_first: list[str] = ()) -> list[Match]:
    """`use_first` - produkty do zużycia najpierw: przepisy z nimi są wyżej."""
    have = [normalize_name(n) for n in have_names if n.strip()]
    if not have:
        return []
    # "Zawsze w domu" (sól, pieprz) też jest - liczy się w "sól i pieprz"
    staples = [i.name for i in db.query(Ingredient).filter(Ingredient.is_staple.is_(True))]
    recipes = db.query(Recipe).options(
        selectinload(Recipe.ingredients).selectinload(RecipeIngredient.ingredient)
    ).all()
    matches = []
    for recipe in recipes:
        needed = sorted({ri.ingredient.name for ri in recipe.ingredients if not ri.ingredient.is_staple})
        if not needed:
            continue
        got = [n for n in needed if in_stock(have, n, staples)]
        missing = [n for n in needed if n not in got]
        # Przepis musi mieć coś z tego, co wpisałeś - same "Zawsze w domu" to za mało
        if any(in_stock(have, n) for n in got) and len(missing) <= max_missing:
            urgent = [u for u in use_first if any(covers(u, n) for n in got)]
            matches.append(Match(recipe=recipe, have=got, missing=missing, use_first=urgent))
    # Najpierw te, które zużywają produkty z kończącym się terminem, potem najmniej braków,
    # potem najwięcej wykorzystanych składników
    matches.sort(key=lambda m: (not m.use_first, len(m.missing), -len(m.have), m.recipe.title.lower()))
    return matches
