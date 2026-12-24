"""Promocje z gazetek sklepów spożywczych.

Skąd bierzemy gazetki:
- Lidl: oficjalna przeglądarka gazetek Lidla (leaflets.schwarz) podaje dla każdej strony
  opis produktów i ceny jako tekst.
- Pozostałe sieci (Biedronka, Kaufland...): serwis Blix pokazuje przy każdej gazetce
  listę ofert (nazwa i cena) jako tekst.

Obrazków stron nie czytamy - AI dostaje tylko tekst, więc wystarczają darmowe limity.
AI wybiera z tekstu produkty spożywcze i nadaje im nazwę składnika (np. "masło"),
po której dopasowujemy je do przepisów.

Każdą gazetkę czytamy tylko raz (PromoLeaflet). Co kilka godzin sprawdzamy, czy pojawiły
się nowe gazetki - pobranie listy to kilka zapytań, AI pracuje tylko przy nowych.
Pobieramy tylko na prywatny użytek, rzadko i bez obciążania stron.
"""

import io
import itertools
import logging
import re
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from bs4 import BeautifulSoup
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import SessionLocal, fold
from ..models import PromoLeaflet, PromoPage, Promotion
from . import ai
from .fetcher import FetchError, fetch_html, fetch_image, fetch_json
from .images import image_for_ai, open_image

log = logging.getLogger(__name__)

# Nazwy sieci do wyświetlenia (klucz = nazwa w ustawieniach i w adresie na Blixie)
STORE_NAMES = {
    "lidl": "Lidl", "biedronka": "Biedronka", "kaufland": "Kaufland", "auchan": "Auchan",
    "carrefour": "Carrefour", "dino": "Dino", "netto": "Netto", "aldi": "Aldi", "stokrotka": "Stokrotka",
    "intermarche": "Intermarché", "lewiatan": "Lewiatan", "polomarket": "POLOmarket", "zabka": "Żabka",
}

# Gazetki bez jedzenia i chemii - nie warto ich czytać (sprawdzamy w tytule i adresie, bez ogonków)
SKIP_WORDS = ("zabaw", "alkohol", "home", "dom-i-ogrod", "ubrani", "odziez", "moda", "modow", "toast", "elektronik",
              "non food", "prezentow", "dzieciecych marzen", "plakat informacyjny", "barek", "bols", "zubrowk",
              "carlo rossi", "becherovk")

LIDL_LIST = "https://www.lidl.pl/c/nasze-gazetki/s10008614"
LIDL_FLYER = "https://endpoints.leaflets.schwarz/v4/flyer?flyer_identifier={slug}&region_id=0&region_code=0"
BLIX_STORE = "https://blix.pl/sklep/{store}/"

# Wersja odczytu gazetek: gazetki odczytane starszą wersją czytamy jeszcze raz
# (2 = z Blixa tylko oferty z ceną)
PARSER_VERSION = 2

# Najwięcej tyle znaków tekstu z jednej gazetki trafia do AI
MAX_LEAFLET_TEXT = 40_000
# Najwięcej tyle nowych gazetek jednej sieci czytamy przy jednym sprawdzeniu
MAX_NEW_LEAFLETS = 8

CHECK_EVERY_SECONDS = 12 * 3600
FIRST_CHECK_SECONDS = 5 * 60


@dataclass
class Leaflet:
    store: str
    title: str
    url: str
    valid_from: date | None = None
    valid_to: date | None = None
    # Tekst gazetki dla AI (Blix: wypełniany dopiero przy czytaniu gazetki)
    text: str = ""


@dataclass
class RefreshStatus:
    running: bool = False
    last_check: datetime | None = None
    # Błędy sieci przy ostatnim sprawdzeniu, np. "Biedronka: strona odpowiedziała błędem 403"
    errors: list[str] = field(default_factory=list)
    # Co teraz czytamy, np. "Biedronka: Od poniedziałku (3/9)"
    progress: str = ""


status = RefreshStatus()
_lock = threading.Lock()


def _skip(title: str, url: str) -> bool:
    text = fold(f"{title} {url}")
    return any(word in text for word in SKIP_WORDS)


def _parse_date(value: str | None) -> date | None:
    try:
        return date.fromisoformat(value[:10]) if value else None
    except ValueError:
        return None


_DM = r"(\d{1,2})\.(\d{1,2})(?:\.(\d{4}))?(?!\d|\s*(?:zł|kg|g|l|ml|%)(?!\w))"
# Przed datą bywa dzień tygodnia: "od czwartku 17.12 do środy 23.12"
_OD, _DO = (rf"\b{word}\s+(?:[^\W\d_]+\.?\s+)?{_DM}" for word in ("od", "do"))
# "02.11-07.11", "02.11.2026 - 07.11.2026"; podgląd (?=...), żeby w "od 12.12 - 12.12-02.01"
# znaleźć też drugi zakres (pierwszy to data z nazwy gazetki sklejona z początkiem ważności)
_RANGE = re.compile(rf"(?<![\d.])(?={_DM}\s*[-–]\s*{_DM})")
_FROM_TO = re.compile(rf"{_OD}\s+{_DO}", re.IGNORECASE)
_FROM = re.compile(_OD, re.IGNORECASE)
_TO = re.compile(_DO, re.IGNORECASE)


def _day(day: str, month: str, year: str | None, today: date) -> date | None:
    try:
        if year:
            return date(int(year), int(month), int(day))
        value = date(today.year, int(month), int(day))
    except ValueError:
        return None
    # Gazetka z przełomu roku: "29.12-04.01" w styczniu to jeszcze grudzień zeszłego roku
    if (value - today).days > 180:
        value = value.replace(year=today.year - 1)
    elif (today - value).days > 180:
        value = value.replace(year=today.year + 1)
    return value


def parse_dates(text: str, today: date | None = None) -> tuple[date | None, date | None]:
    """Daty obowiązywania z tytułu gazetki, np. 'Od poniedziałku - 02.11-07.11' albo
    'Gazetka Tygodnia od czwartku 17.12 do środy 23.12'."""
    today = today or date.today()
    # Własne daty Blixa stoją na końcu, wcześniejsze mogą być częścią nazwy gazetki
    if matches_ := [*_RANGE.finditer(text)] or [*_FROM_TO.finditer(text)]:
        match = matches_[-1]
        d1, m1, y1, d2, m2, y2 = match.groups()
        start, end = _day(d1, m1, y1, today), _day(d2, m2, y2, today)
        if start and end and end < start:
            end = end.replace(year=end.year + 1)
        return start, end
    start, end = _FROM.search(text), _TO.search(text)
    return start and _day(*start.groups(), today), end and _day(*end.groups(), today)


# "Kaufland - gazetka promocyjna Mocny Start od poniedziałku 21.12 do środy 23.12"
_TITLE_START = re.compile(r"^.*?\s[-–]\s*gazetka promocyjna\s+", re.IGNORECASE)
_TITLE_DATES = re.compile(rf"(?:\s+{_OD})?(?:\s+{_DO})?\s*$|\s*[-–]?\s*{_DM}\s*[-–]\s*{_DM}\s*$", re.IGNORECASE)


def leaflet_name(title: str) -> str:
    """Sama nazwa gazetki, bez sklepu i dat: "Mocny Start", "Od wtorku", "Katalog dziecięcych marzeń"."""
    return _TITLE_DATES.sub("", _TITLE_START.sub("", title.strip()), count=1).strip()


# Gazetka bez daty końca obowiązuje najwyżej tyle dni od początku (albo od pobrania, gdy nie ma żadnej daty)
DEFAULT_DAYS = 14
# Tyle dni po końcu pamiętamy, że gazetkę już czytaliśmy - Blix pokazuje jeszcze zakończone
REMEMBER_DAYS = 30


# --- Lidl ---

def lidl_leaflets() -> list[Leaflet]:
    """Aktualne gazetki Lidla z tekstem stron (opisy produktów i ceny)."""
    html, _ = fetch_html(LIDL_LIST)
    slugs = list(dict.fromkeys(re.findall(r"/l/pl/gazetki/([a-z0-9-]+)/ar/\d+", html)))
    leaflets = []
    for slug in slugs:
        # "Katalog" to u Lidla oferta bez jedzenia (sprzęt, ubrania)
        if _skip(slug, "") or "katalog" in slug:
            continue
        try:
            data = fetch_json(LIDL_FLYER.format(slug=slug))
        except FetchError as exc:
            log.warning("Gazetka Lidla %s: %s", slug, exc)
            continue
        flyer = data.get("flyer") if isinstance(data, dict) else None
        if not isinstance(flyer, dict):
            continue
        leaflets.append(lidl_leaflet(slug, flyer))
    return leaflets


def lidl_leaflet(slug: str, flyer: dict) -> Leaflet:
    lines = []
    for page in flyer.get("pages") or []:
        parts = [str(page.get(key) or "").strip() for key in ("altText", "keyWords")]
        if any(parts):
            lines.append(f"Strona {page.get('number', '?')}: " + " | ".join(p for p in parts if p))
    title = " ".join(str(flyer.get(key) or "") for key in ("name", "title")).strip() or slug
    return Leaflet(
        store="Lidl",
        title=title,
        url=f"https://www.lidl.pl/l/pl/gazetki/{slug}/ar/0",
        valid_from=_parse_date(flyer.get("offerStartDate") or flyer.get("startDate")),
        valid_to=_parse_date(flyer.get("offerEndDate") or flyer.get("endDate")),
        text="\n".join(lines),
    )


# --- Blix (pozostałe sieci) ---

def blix_leaflets(store: str) -> list[Leaflet]:
    """Gazetki sieci z Blixa (bez tekstu - ten pobiera blix_text przy czytaniu gazetki)."""
    html, url = fetch_html(BLIX_STORE.format(store=store))
    return blix_leaflet_list(html, url, store)


def blix_leaflet_list(html: str, base_url: str, store: str) -> list[Leaflet]:
    soup = BeautifulSoup(html, "html.parser")
    pattern = re.compile(rf"/sklep/{re.escape(store)}/gazetka/(\d+)")
    found: dict[str, Leaflet] = {}
    for link in soup.find_all("a", href=pattern):
        leaflet_id = pattern.search(link["href"]).group(1)
        title = (link.get("title") or link.get_text(" ", strip=True)).strip()
        if leaflet_id in found:
            # Ten sam link bywa dwa razy (okładka i tytuł) - zostawiamy dłuższy opis
            if len(title) > len(found[leaflet_id].title):
                found[leaflet_id].title = title
            continue
        found[leaflet_id] = Leaflet(
            store=STORE_NAMES.get(store, store.capitalize()),
            title=title,
            url=f"https://blix.pl/sklep/{store}/gazetka/{leaflet_id}/",
        )
    for leaflet in found.values():
        leaflet.valid_from, leaflet.valid_to = parse_dates(leaflet.title)
    return list(found.values())


def blix_text(html: str) -> tuple[str, str]:
    """(tytuł z datami, lista ofert jako tekst) ze strony gazetki na Blixie."""
    soup = BeautifulSoup(html, "html.parser")
    heading = soup.find("h1")
    title = heading.get_text(" ", strip=True) if heading else (soup.title.get_text(strip=True) if soup.title else "")
    offers = soup.find(lambda tag: tag.name in ("h2", "h3", "h4") and "oferty z tej gazetki" in tag.get_text().lower())
    if offers is not None:
        section = offers.find_parent("section") or offers.parent
        root = section
    else:
        for tag in soup(["script", "style", "nav", "header", "footer", "noscript"]):
            tag.decompose()
        root = soup.find("main") or soup.body or soup
    lines = [line.strip() for line in root.get_text("\n").splitlines()]
    # Usuwamy powtórzenia (ta sama oferta bywa kilka razy)
    text = "\n".join(dict.fromkeys(priced_offers(lines)))
    return title, text[:MAX_LEAFLET_TEXT]


_PRICE = re.compile(r"\d+[,.]\d{2}\s*zł", re.IGNORECASE)
_ONLY_PRICE = re.compile(r"[-–\s]*\d+[,.]\d{2}\s*zł\S*(\s.*)?", re.IGNORECASE)
# Rabat, np. "-30%", "- 25 %"; w osobnej linii dołącza do oferty przed nim
_PERCENT = re.compile(r"[-–]\s*(\d{1,2})\s*%")
_ONLY_PERCENT = re.compile(r"\s*[-–]\s*\d{1,2}\s*%\s*")
# Cena doklejona do nazwy: "Półbagietka graham 1,49 zł"
_NAME_PRICE = re.compile(r"\s+\d+[,.]\d{2}\s*zł.*$", re.IGNORECASE)


# Najniższa sensowna cena. Blix przy części ofert Kauflandu podaje "0,01 zł" zamiast prawdziwej ceny
# (cukier puder, sok, śmietanka...) - taka promocja nic nie mówi i myli plakietki w Zakupach.
MIN_PRICE = 0.10


def price_value(price: str) -> float | None:
    """Pierwsza kwota z ceny: "2,49 zł/kg" -> 2.49; None, gdy nie ma liczby."""
    match = re.search(r"\d+(?:[,.]\d{1,2})?", price or "")
    return float(match.group().replace(",", ".")) if match else None


def real_price(price: str) -> bool:
    """Czy to prawdziwa cena (nie zaślepka "0,01 zł")."""
    value = price_value(price)
    return value is None or value >= MIN_PRICE


def priced_offers(lines: list[str]) -> list[str]:
    """Tylko oferty z ceną: "Masło ekstra 2,49 zł". Cena w osobnej linii dołącza do nazwy przed nią.

    Na Blixie większość ofert ma tylko "Zobacz" bez ceny - takich nie bierzemy
    (bez ceny promocja nic nie mówi, a AI miałoby 2-3 razy więcej tekstu do przeczytania).
    """
    offers, previous = [], ""
    for line in (line for line in lines if line):
        if _ONLY_PERCENT.fullmatch(line):
            if offers and not previous:
                offers[-1] += f" {line.strip()}"
            continue
        if _ONLY_PRICE.fullmatch(line):
            if previous and real_price(line):
                offers.append(f"{previous} {line}")
            previous = ""
        elif _PRICE.search(line):
            if real_price(_PRICE.search(line).group()):
                offers.append(line)
            previous = ""
        else:
            previous = line
    return offers


# --- Sprawdzanie i zapis ---

def configured_stores() -> list[str]:
    return [s.strip().lower() for s in get_settings().promo_stores.split(",") if s.strip()]


def _store_leaflets(store: str) -> list[Leaflet]:
    return lidl_leaflets() if store == "lidl" else blix_leaflets(store)


def _read(leaflet: Leaflet) -> list[ai.AiPromotion]:
    if not leaflet.text:  # Blix: tekst ofert jest na stronie gazetki
        html, _ = fetch_html(leaflet.url)
        title, leaflet.text = blix_text(html)
        start, end = parse_dates(title)
        leaflet.valid_from, leaflet.valid_to = start or leaflet.valid_from, end or leaflet.valid_to
    if not leaflet.text.strip() or expired(leaflet, date.today()):
        return []
    return ai.promotions_from_text(leaflet.store, leaflet.title, leaflet.text)


def last_day(leaflet: Leaflet | PromoLeaflet) -> date | None:
    """Ostatni dzień gazetki; bez daty końca - DEFAULT_DAYS od początku. None = nic o niej nie wiemy."""
    if leaflet.valid_to is not None:
        return leaflet.valid_to
    start = leaflet.valid_from
    if start is None and isinstance(leaflet, PromoLeaflet):
        start = leaflet.fetched_at.date()
    return start + timedelta(days=DEFAULT_DAYS) if start is not None else None


def expired(leaflet: Leaflet | PromoLeaflet, today: date) -> bool:
    end = last_day(leaflet)
    return end is not None and end < today


def _fill_dates(db: Session) -> None:
    """Gazetki odczytane przed 0.33.2 nie mają dat, choć stoją one w tytule ("do środy 23.12")."""
    for row in db.query(PromoLeaflet).filter(PromoLeaflet.valid_to.is_(None)):
        start, end = parse_dates(row.title, row.fetched_at.date())
        row.valid_from, row.valid_to = row.valid_from or start, end
    db.commit()


def _forget_old(db: Session, today: date) -> None:
    """Kasuje promocje zakończonych gazetek. Sam wpis zostaje na REMEMBER_DAYS: bez niego gazetka,
    którą sklep wciąż pokazuje, byłaby pobierana od nowa przy każdym sprawdzeniu."""
    for old in db.query(PromoLeaflet):
        if not expired(old, today - timedelta(days=1)):
            continue
        delete_crops(old)
        if expired(old, today - timedelta(days=REMEMBER_DAYS)):
            db.delete(old)
        else:
            old.promotions = []
    db.commit()


def clean_name(name: str) -> str:
    """Nazwa bez doklejonej ceny: "Półbagietka graham 1,49 zł" -> "Półbagietka graham"."""
    return _NAME_PRICE.sub("", name).strip() or name.strip()


# Akcje na kilka sztuk: "drugi tańszy produkt 80% taniej", "2. sztuka -50%", "trzeci za 1 zł" nie,
# tylko z procentem; "2+1", "1+1 gratis".
_NTH = {"drug": 2, "2": 2, "trzec": 3, "3": 3, "czwart": 4, "4": 4}
_ORD = r"(drug|trzec|czwart)\w*|([234])\."
# "drugi tańszy produkt 80% taniej", "2. sztuka -50%"
_NTH_PERCENT = re.compile(rf"(?:{_ORD})\s+(?:\w+\s+){{0,3}}?[-–]?\s*(\d{{1,3}})\s*%", re.IGNORECASE)
# "-50% na drugi produkt"
_PERCENT_NTH = re.compile(rf"(\d{{1,3}})\s*%\s+(?:taniej\s+)?na\s+(?:{_ORD})", re.IGNORECASE)
_PLUS = re.compile(r"\b(\d)\s*\+\s*(\d)\b(?!\s*(?:kg|g|l|ml)\b)", re.IGNORECASE)


def multi_buy_discount(text: str) -> int | None:
    """Rabat na sztukę przy akcji na kilka sztuk, w %; None, gdy to nie taka akcja.

    "drugi 80% taniej" - za dwie sztuki płacisz 100% + 20%, czyli każda 40% taniej.
    "2+1" - trzy sztuki w cenie dwóch, każda 33% taniej.
    """
    if match := _PLUS.search(text):
        paid, free = int(match.group(1)), int(match.group(2))
        if paid and free:
            return round(100 * free / (paid + free))
    for pattern, ordinal in ((_NTH_PERCENT, (1, 2)), (_PERCENT_NTH, (2, 3))):
        if match := pattern.search(text):
            word = (match.group(ordinal[0]) or match.group(ordinal[1])).lower()
            count = next(n for key, n in _NTH.items() if word.startswith(key))
            percent_group = 3 if pattern is _NTH_PERCENT else 1
            return round(min(int(match.group(percent_group)), 100) / count)
    return None


def discount_of(promo: Promotion) -> int:
    """Rabat w %: zapisany przez AI albo odczytany z dopisku/ceny ("-30%").

    Przy akcjach na kilka sztuk ("drugi 80% taniej", "2+1") liczymy rabat na sztukę:
    AI zapisuje wtedy często procent z gazetki (80), a realnie każda sztuka jest 40% taniej.
    """
    multi = multi_buy_discount(f"{promo.price} {promo.note}")
    if multi is not None:
        return multi if 0 < multi < 100 else 0
    if 0 < (promo.discount or 0) < 100:
        return promo.discount
    match = _PERCENT.search(f"{promo.note} {promo.price}")
    return int(match.group(1)) if match else 0


def _promotion(product: ai.AiPromotion, image: str = "") -> Promotion:
    discount = product.discount if 0 < product.discount < 100 else 0
    name = clean_name(product.name)
    # Składnik, który nie pasuje do nazwy z gazetki (AI: "Schab bez kości" -> "sól"), pomijamy
    ingredient = product.ingredient if name_fits(name, product.ingredient) else ""
    return Promotion(name=name[:300], category=product.category,
                     ingredient=ingredient[:200], price=product.price[:100], note=product.note[:300],
                     discount=discount, image=image)


# Słowa z nazw w gazetce, które nie mówią, który to produkt
_PACKAGE_WORDS = {"zestaw", "opakowanie", "rodzaje", "różne", "puszka", "pudełko", "butelka", "sztuka",
                  "produkt", "produkty", "wybrane", "smaki", "rodzaj", "gramatura"}


def _marks(name: str, ingredient: str) -> set[str]:
    """Wyróżniki produktu (marka, odmiana) bez słów składnika i opakowania, po 5 liter (odmiana słów)."""
    skip = {w[:5] for w in _long_words(ingredient)}
    return {w[:5] for w in _long_words(clean_name(name))
            if len(w) >= 4 and not w.isdigit() and w not in _PACKAGE_WORDS and w[:5] not in skip}


def same_product(a: Promotion, b: Promotion) -> bool:
    """Ten sam produkt opisany dwa razy: z tekstu Blixa ("Herbata Basilur", bez zdjęcia) i ze strony
    gazetki ("BASILUR Herbata różne rodzaje 75 g puszka", ze zdjęciem). Ta sama cena i wspólna marka."""
    price = price_value(a.price)
    if price is None or price != price_value(b.price):
        return False
    return bool(_marks(a.name, a.ingredient) & _marks(b.name, b.ingredient or a.ingredient))


def with_photo_twins(rows: list[Promotion]) -> tuple[list[Promotion], dict[int, Promotion]]:
    """Łączy dublety tekst/strona w tej samej gazetce: zostaje wpis z tekstu (krótsza, ładniejsza nazwa),
    a zdjęcie bierze od bliźniaka ze strony, który znika z listy. Zwraca (lista, id -> wpis ze zdjęciem)."""
    photo_of: dict[int, Promotion] = {}
    used: set[int] = set()
    by_leaflet: dict[int, list[Promotion]] = {}
    for row in rows:
        by_leaflet.setdefault(row.leaflet_id, []).append(row)
    for group in by_leaflet.values():
        photos = [p for p in group if p.image]
        for row in group:
            if row.image:
                continue
            twin = next((p for p in photos if same_product(row, p)), None)
            if twin is not None:
                photo_of[row.id] = twin
                used.add(twin.id)
    return [r for r in rows if r.id not in used], photo_of


# Wycinek produktu ze strony gazetki: tyle pikseli najwyżej (miniatura na liście)
CROP_SIZE = 240


def crop_product(jpeg: bytes, box: list[int]) -> str:
    """Wycina produkt ze strony gazetki (box w skali 0-1000) i zapisuje. Zwraca nazwę pliku albo ""."""
    if len(box) != 4:
        return ""
    top, left, bottom, right = (min(max(v, 0), 1000) for v in box)
    if bottom - top < 20 or right - left < 20:  # za mały prostokąt - pewnie pomyłka AI
        return ""
    try:
        page = open_image(io.BytesIO(jpeg))
        width, height = page.size
        crop = page.crop((left * width // 1000, top * height // 1000, right * width // 1000,
                          bottom * height // 1000)).convert("RGB")
        crop.thumbnail((CROP_SIZE, CROP_SIZE))
        folder = get_settings().promo_dir
        folder.mkdir(parents=True, exist_ok=True)
        filename = f"{uuid.uuid4().hex}.jpg"
        crop.save(folder / filename, "JPEG", quality=85)
        return filename
    except OSError as exc:
        log.warning("Wycinek z gazetki: %s", exc)
        return ""


def delete_crops(leaflet: PromoLeaflet) -> None:
    for promo in leaflet.promotions:
        if promo.image:
            (get_settings().promo_dir / promo.image).unlink(missing_ok=True)


def _save(db: Session, leaflet: Leaflet, products: list[ai.AiPromotion], error: str = "") -> None:
    row = db.query(PromoLeaflet).filter_by(url=leaflet.url).one_or_none()
    if row is None:
        row = PromoLeaflet(url=leaflet.url, store=leaflet.store)
        db.add(row)
    row.title, row.valid_from, row.valid_to = leaflet.title[:300], leaflet.valid_from, leaflet.valid_to
    row.status, row.error, row.fetched_at = ("failed" if error else "done"), error, datetime.now()
    row.parser = PARSER_VERSION
    delete_crops(row)
    row.promotions = [
        _promotion(p) for p in products
    ]
    db.commit()


def refresh() -> None:
    """Sprawdza gazetki wszystkich sieci z ustawień i czyta nowe. Wywoływać w tle."""
    if not _lock.acquire(blocking=False):
        return  # już trwa
    status.running, errors = True, []
    try:
        today = date.today()
        with SessionLocal() as db:
            _fill_dates(db)
            _forget_old(db, today)
            done = {row.url for row in db.query(PromoLeaflet).filter_by(status="done", parser=PARSER_VERSION)}
            queues = []
            for store in configured_stores():
                name = STORE_NAMES.get(store, store.capitalize())
                status.progress = f"{name}: lista gazetek"
                try:
                    leaflets = _store_leaflets(store)
                except FetchError as exc:
                    log.warning("Gazetki %s: %s", name, exc)
                    errors.append(f"{name}: {exc}")
                    continue
                new = [lf for lf in leaflets if lf.url not in done and not expired(lf, today)
                       and not _skip(lf.title, lf.url)]
                new.sort(key=lambda lf: not is_main(lf.title))  # główne najpierw - limit nie może ich uciąć
                queues.append(new[:MAX_NEW_LEAFLETS])
            # Na zmianę ze wszystkich sieci, żeby jedna z wieloma gazetkami nie blokowała reszty
            order = [lf for group in itertools.zip_longest(*queues) for lf in group if lf is not None]
            for number, leaflet in enumerate(order, 1):
                status.progress = f"{leaflet.store}: {leaflet.title} ({number}/{len(order)})"
                try:
                    products = _read(leaflet)
                except (FetchError, ai.AiError) as exc:
                    log.warning("Gazetka %s %s: %s", leaflet.store, leaflet.title, exc)
                    _save(db, leaflet, [], str(exc))
                    if isinstance(exc, ai.AiError):
                        errors.append(f"{leaflet.store}: {exc}")
                        return  # AI nie działa (np. limit) - spróbujemy przy następnym sprawdzeniu
                    continue
                _save(db, leaflet, products)
    except Exception as exc:  # błąd w naszym kodzie nie może zatrzymać wątku sprawdzania
        log.exception("Sprawdzanie gazetek")
        errors.append(f"Nieoczekiwany błąd: {exc}")
    finally:
        status.running, status.last_check, status.errors, status.progress = False, datetime.now(), errors, ""
        _lock.release()


# --- Nocne czytanie obrazków stron (ceny, których Blix nie podaje w tekście) ---

# Tyle stron najwyżej czyta AI w ciągu jednej nocy (darmowy limit Gemini jest też dla czatu i importu)
PAGES_PER_NIGHT = 150
# Godziny, w których czytamy strony (czas serwera)
NIGHT_HOURS = range(1, 6)
# Główne gazetki tygodnia - tylko je czytamy stronami. Wzorzec dla samej nazwy (leaflet_name, bez ogonków):
# w całym tytule "od czwartku" stoi dziś przy dacie każdej gazetki, także z zabawkami.
_MAIN_NAME = re.compile(r"od (?:poniedzialku|wtorku|srody|czwartku|piatku|soboty|niedzieli)\b|gazetka\b|mocny start\b"
                        r"|.*\b(?:oferta tygodnia|gazetka tygodnia|aktualna gazetka)\b")


def is_main(title: str) -> bool:
    return not _skip(title, "") and _MAIN_NAME.match(fold(leaflet_name(title))) is not None


def blix_page_images(html: str, leaflet_id: str) -> list[str]:
    """Adresy obrazków kolejnych stron gazetki z HTML-a Blixa (imgproxy.blix.pl/image/leaflet/<id>/...)."""
    soup = BeautifulSoup(html, "html.parser")
    needle = f"/image/leaflet/{leaflet_id}/"
    found: dict[str, str] = {}
    for tag in soup.find_all(["img", "source"]):
        candidates = [tag.get("data-src"), tag.get("src")]
        srcset = tag.get("srcset") or tag.get("data-srcset") or ""
        candidates += [part.strip().split(" ")[0] for part in srcset.split(",")]
        for url in candidates:
            if url and needle in url:
                found.setdefault(url.split("?")[0], url)  # ta sama strona w kilku rozmiarach - raz
                break
    return list(found.values())


def _leaflet_id(url: str) -> str:
    match = re.search(r"/gazetka/(\d+)", url)
    return match.group(1) if match else ""


def _page_images(leaflet: PromoLeaflet, want: int) -> list[str]:
    """Obrazki stron gazetki; Blix pokazuje je partiami (?pageNumber=N), więc dociągamy, aż starczy."""
    leaflet_id = _leaflet_id(leaflet.url)
    html, _ = fetch_html(leaflet.url)
    images = blix_page_images(html, leaflet_id)
    number = 2
    while len(images) < want and number <= want + 5:
        try:
            html, _ = fetch_html(f"{leaflet.url}?pageNumber={number}")
        except FetchError:
            break
        new = [url for url in blix_page_images(html, leaflet_id) if url not in images]
        if not new:
            break
        images += new
        number += 1
    return images


# "Od wtorku, Z ladą tradycyjną" - ta sama gazetka co "Od wtorku", tylko dla sklepów z ladą
_COUNTER = re.compile(r"\W+z lada tradycyjna\b.*")


def _without_twins(leaflets: list[PromoLeaflet]) -> list[PromoLeaflet]:
    """Pomija wersję "z ladą", gdy jest też zwykła z tymi samymi datami - nie czytamy dwa razy tych samych stron."""
    def key(leaflet: PromoLeaflet, name: str) -> tuple:
        return leaflet.store, name, leaflet.valid_from, leaflet.valid_to

    names = {lf.url: fold(leaflet_name(lf.title)) for lf in leaflets}
    plain = {key(lf, names[lf.url]) for lf in leaflets if not _COUNTER.search(names[lf.url])}
    return [lf for lf in leaflets
            if not _COUNTER.search(names[lf.url]) or key(lf, _COUNTER.sub("", names[lf.url])) not in plain]


def _main_leaflets(db: Session, today: date) -> list[list[PromoLeaflet]]:
    """Główne gazetki tygodnia z Blixa, pogrupowane na sieci (Lidl ma ceny w tekście)."""
    rows = [lf for lf in db.query(PromoLeaflet).filter_by(status="done")
            if "blix.pl" in lf.url and not expired(lf, today) and is_main(lf.title)]
    stores: dict[str, list[PromoLeaflet]] = {}
    for row in sorted(_without_twins(rows), key=lambda lf: lf.valid_from or today):
        stores.setdefault(row.store, []).append(row)
    return list(stores.values())


def read_pages(limit: int = PAGES_PER_NIGHT) -> int:
    """Czyta obrazki stron głównych gazetek i dopisuje produkty z cenami. Zwraca liczbę przeczytanych stron."""
    if not _lock.acquire(blocking=False):
        return 0
    status.running, read = True, 0
    # Wpisy dopisane ze stron gazetek (nie z tekstu) - z nimi nie łączymy kolejnych produktów
    from_pages: set[int] = set()
    try:
        today = date.today()
        with SessionLocal() as db:
            queues = []
            for group in _main_leaflets(db, today):
                for leaflet in group:
                    done = {page.number for page in leaflet.pages}
                    try:
                        images = _page_images(leaflet, len(done) + limit)
                    except FetchError as exc:
                        log.warning("Strony gazetki %s %s: %s", leaflet.store, leaflet.title, exc)
                        continue
                    queues.append([(leaflet, n, url) for n, url in enumerate(images, 1) if n not in done])
            # Na zmianę ze wszystkich gazetek, żeby każda sieć dostała część nocnego limitu
            order = [item for group in itertools.zip_longest(*queues) for item in group if item is not None][:limit]
            for leaflet, number, url in order:
                status.progress = f"{leaflet.store}: strona {number} ({read + 1}/{len(order)})"
                try:
                    jpeg = image_for_ai(fetch_image(url))
                except Exception as exc:  # nie tylko OSError: zepsuty AVIF to RuntimeError. Pomijamy samą tę stronę
                    log.warning("Strona %s gazetki %s: %s", number, leaflet.title, exc)
                    leaflet.pages.append(PromoPage(number=number, status="failed"))
                    db.commit()
                    continue
                try:
                    products = ai.promotions_from_image(leaflet.store, leaflet.title, jpeg)
                except ai.AiError as exc:
                    log.warning("Strona %s gazetki %s: %s - kończę na tę noc", number, leaflet.title, exc)
                    break  # zwykle wyczerpany limit - dokończymy następnej nocy
                known = {p.name.lower(): p for p in leaflet.promotions}
                for product in products:
                    old = known.get(clean_name(product.name).lower())
                    if old is None:
                        # Ten sam produkt pod inną nazwą z tekstu Blixa - zdjęcie trafia do niego, bez dubletu
                        new = _promotion(product)
                        # (tylko wpisy z tekstu - nie te dopisane już ze stron, np. dwa warianty w tej samej cenie)
                        old = next((p for p in leaflet.promotions
                                    if p.id is not None and not p.image and p.id not in from_pages
                                    and same_product(p, new)), None)
                    if old is not None and old.image:
                        continue
                    image = crop_product(jpeg, product.box)
                    if old is None:
                        added = _promotion(product, image)
                        leaflet.promotions.append(added)
                        db.flush()
                        from_pages.add(added.id)
                    else:  # znany już z tekstu - dokładamy zdjęcie i rabat
                        old.image = image
                        old.discount = old.discount or _promotion(product).discount
                leaflet.pages.append(PromoPage(number=number))
                db.commit()
                read += 1
    except Exception:
        log.exception("Czytanie stron gazetek")
    finally:
        status.running, status.progress = False, ""
        _lock.release()
    return read


def _night_loop() -> None:
    last_night = None
    while True:
        time.sleep(20 * 60)
        now = datetime.now()
        if now.hour in NIGHT_HOURS and last_night != now.date() and not status.running:
            read_pages()
            last_night = now.date()


def refresh_in_background() -> None:
    threading.Thread(target=refresh, name="promotions-refresh", daemon=True).start()


def _loop() -> None:
    time.sleep(FIRST_CHECK_SECONDS)
    while True:
        refresh()
        time.sleep(CHECK_EVERY_SECONDS)


def start_scheduler() -> None:
    settings = get_settings()
    if configured_stores() and settings.ai_enabled and settings.promo_auto_refresh:
        threading.Thread(target=_loop, name="promotions", daemon=True).start()
        if settings.promo_read_pages:
            threading.Thread(target=_night_loop, name="promotions-pages", daemon=True).start()


# --- Dopasowanie do przepisów ---

def matches(promo: str, needed: str) -> bool:
    """Czy produkt z promocji pasuje do składnika przepisu: 'ser żółty' ~ 'ser', 'mąka' ~ 'mąka pszenna'."""
    if not promo or not needed:
        return False
    return promo == needed or needed.startswith(promo + " ") or promo.startswith(needed + " ")


def name_fits(product: str, ingredient: str) -> bool:
    """Czy nazwa z gazetki mówi o tym składniku: początek któregoś słowa ("sól" -> "só", "jajko" -> "jaj",
    "ser żółty" -> "ser"/"żół") musi być w nazwie produktu. Chroni przed złym przypisaniem przez AI
    (cena schabu przy soli i pieprzu). Tak samo w aplikacji (frontend/src/lib/promo.ts: nameFits)."""
    stems = [_stem(w) for w in ingredient.lower().split() if len(w) >= 3]
    if not product or not stems:
        return True
    name = product.lower()
    return any(stem in name for stem in stems)


def current(db: Session) -> list[Promotion]:
    """Promocje z gazetek, które jeszcze obowiązują (także te od przyszłego tygodnia)."""
    today = date.today()
    rows = (
        db.query(Promotion).join(PromoLeaflet)
        .filter((PromoLeaflet.valid_to.is_(None)) | (PromoLeaflet.valid_to >= today))
        .all()
    )
    # Bez daty końca promocja nie może wisieć bez końca (patrz last_day)
    rows = [p for p in rows if not expired(p.leaflet, today)]
    # Zaślepki "0,01 zł" zapisane przed 0.18.1 też pomijamy
    rows = [p for p in rows if real_price(p.price)]
    return sorted(rows, key=lambda p: (p.leaflet.store, p.ingredient, p.price))


def label(promo: Promotion) -> str:
    """Krótki opis na plakietkę, np. 'Lidl 2,49 zł'."""
    return f"{promo.leaflet.store} {promo.price}".strip()


def _stem(word: str) -> str:
    return word[:3] if len(word) >= 4 else word[:2]


def _long_words(text: str) -> list[str]:
    return [w for w in re.split(r"[^\w%]+", text.lower()) if len(w) >= 3]


def details_fit(product: str, promo: str, needed: str) -> bool:
    """Gdy potrzebny składnik jest dokładniejszy niż ten z promocji ("sok z cytryny" a promocja na "sok"),
    nazwa produktu musi zawierać całą nazwę składnika, słowo po słowie (krótkie jak "z" pomijamy):
    "Sok z cytryn 100%" pasuje, a "Sok pomarańczowy" ani "Sok NFC imbir z cytryną" nie.
    Tak samo w aplikacji (promo.ts: detailsFit)."""
    if not product or not needed.startswith(promo + " "):
        return True
    stems = [_stem(w) for w in _long_words(needed)]
    words = _long_words(product)
    return any(
        all(words[i + k].startswith(stem) for k, stem in enumerate(stems))
        for i in range(len(words) - len(stems) + 1)
    )


def fits(promo: Promotion, name: str) -> bool:
    """Czy ta promocja naprawdę jest na ten składnik / produkt z listy zakupów."""
    return (matches(promo.ingredient, name) and name_fits(promo.name, promo.ingredient)
            and details_fit(promo.name, promo.ingredient, name))


def find_for(name: str, promos: list[Promotion]) -> Promotion | None:
    """Promocja na ten składnik (najpierw dokładnie ta sama nazwa)."""
    hits = [p for p in promos if fits(p, name)]
    hits.sort(key=lambda p: p.ingredient != name)
    return hits[0] if hits else None


def find_per_store(name: str, promos: list[Promotion]) -> list[Promotion]:
    """Najlepsza promocja na ten składnik w każdym sklepie - aplikacja pokaże tylko wybrane sklepy."""
    stores: dict[str, list[Promotion]] = {}
    for promo in promos:
        stores.setdefault(promo.leaflet.store, []).append(promo)
    found = [find_for(name, store_promos) for store_promos in stores.values()]
    return [p for p in found if p is not None]
