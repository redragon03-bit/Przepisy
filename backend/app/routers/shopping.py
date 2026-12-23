"""API listy zakupów: pozycje z przepisów albo dopisane ręcznie, odhaczanie, wysyłka do HA."""

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..auth import CurrentUser, current_user, owned, require_auth, require_owner
from ..database import fold, get_db
from ..models import MealPlanEntry, Promotion, Recipe, ShoppingItem
from ..schemas import (
    PromoHit,
    ShoppingFromPlan,
    ShoppingFromRecipe,
    ShoppingItemIn,
    ShoppingItemOut,
    ShoppingItemPatch,
    ShoppingResult,
)
from ..services import aisle_guess, plan_sensor, promotions, shopping, usage
from ..services.aisles import aisle, aisle_order
from ..services.ingredients import guess_ingredient_name
from ..services.kitchen import OWNER

AISLE_ORDER = {name: index for index, name in enumerate(aisle_order())}

router = APIRouter(prefix="/api/shopping", tags=["zakupy"], dependencies=[Depends(require_auth)])


def to_out(item: ShoppingItem, promos: list[Promotion] | None = None) -> ShoppingItemOut:
    """`promos` - aktualne promocje (patrz services/promotions.py); None = nie sprawdzamy."""
    name = aisle(item.name or item.text)
    found: list[Promotion] = []
    if promos and not item.checked:
        found = promotions.find_per_store(item.name or guess_ingredient_name(item.text), promos)
    hits = [PromoHit(ingredient=p.ingredient, store=p.leaflet.store, label=promotions.label(p)) for p in found]
    return ShoppingItemOut(id=item.id, text=item.text, recipes=item.recipes, checked=item.checked,
                           aisle=name, aisle_order=AISLE_ORDER[name], in_ha=bool(item.ha_text),
                           promo=hits[0].label if hits else "", promos=hits)


def _mine(db: Session, user: CurrentUser):
    return db.query(ShoppingItem).filter(owned(ShoppingItem.user_id, user))


def _all(db: Session, user: CurrentUser) -> list[ShoppingItemOut]:
    promos = [p for p in promotions.current(db) if p.ingredient]
    return [to_out(i, promos) for i in _mine(db, user).order_by(ShoppingItem.checked, ShoppingItem.id)]


def _learn_unknown(items: list[ShoppingItemOut], background: BackgroundTasks) -> list[ShoppingItemOut]:
    """Pozycje z działu "Inne" wysyłamy w tle do AI (services/aisle_guess.py)."""
    missing = aisle_guess.unknown([i.text for i in items if i.aisle == "Inne" and not i.checked])
    if missing:
        background.add_task(aisle_guess.learn, missing)
    return items


def _last_id(db: Session) -> int:
    return db.query(func.max(ShoppingItem.id)).scalar() or 0


def _publish(user: CurrentUser) -> None:
    # Czujnik zakupów w HA pokazuje listę właściciela
    if user.is_owner:
        plan_sensor.publish_in_background()


def _tidy_and_commit(db: Session, user: CurrentUser, added_after: int | None = None,
                     ha_first: list[tuple[str, str]] = (), **kwargs) -> None:
    """Porządek listy (shopping.tidy), zapis, a dopiero potem zmiany w HA - baza nie czeka na HA.

    `ha_first` - zmiany w HA, które mają pójść przed tymi z porządków.
    """
    _removed, ha_changes = shopping.tidy(db, user, added_after, **kwargs)
    db.commit()
    shopping.update_in_home_assistant([*ha_first, *ha_changes])
    _publish(user)


def _kept(db: Session, user: CurrentUser, item_id: int, text: str) -> ShoppingItem | None:
    """Pozycja po porządkach: ta sama albo ta, z którą się połączyła (ten sam tekst, do kupienia)."""
    item = db.get(ShoppingItem, item_id)
    if item is not None:
        return item
    wanted = " ".join(fold(text).split())
    return next((i for i in _mine(db, user).filter(ShoppingItem.checked.is_(False)).order_by(ShoppingItem.id)
                 if " ".join(fold(i.text).split()) == wanted), None)


def _get(db: Session, item_id: int, user: CurrentUser) -> ShoppingItem:
    item = db.get(ShoppingItem, item_id)
    if item is None or item.user_id != user.id:
        raise HTTPException(404, "Nie ma takiej pozycji")
    return item


def _promos(db: Session) -> list[Promotion]:
    return [p for p in promotions.current(db) if p.ingredient]


@router.get("", response_model=list[ShoppingItemOut])
def list_items(background: BackgroundTasks, db: Session = Depends(get_db),
               user: CurrentUser = Depends(current_user)):
    """Najpierw nieodhaczone, potem odhaczone; w kolejności dodania.

    Pozycje z działu "Inne" w tle wysyłamy do AI (services/aisle_guess.py) - po odświeżeniu są w swoim dziale.
    Powtórzenia (np. dopisane wcześniej, przed porządkowaniem) znikają przy odczycie.
    """
    removed, ha_changes = shopping.tidy(db, user)
    if removed:
        db.commit()
        shopping.update_in_home_assistant(ha_changes)
    return _learn_unknown(_all(db, user), background)


@router.post("/sync", response_model=list[ShoppingItemOut], dependencies=[Depends(require_owner)])
def sync(background: BackgroundTasks, db: Session = Depends(get_db)):
    """Pobiera zmiany z listy w Home Assistant (odhaczenia, nowe pozycje) i zwraca całą listę."""
    last = _last_id(db)
    try:
        shopping.sync_with_home_assistant(db)
    except shopping.ShoppingError as exc:
        raise HTTPException(502, str(exc)) from exc
    _tidy_and_commit(db, OWNER, added_after=last)
    # Telefon właściciela odświeża listę przez /sync, więc tu też pytamy AI o nieznane działy
    return _learn_unknown(_all(db, OWNER), background)


@router.post("", response_model=ShoppingItemOut, status_code=201)
def add_item(data: ShoppingItemIn, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)):
    last = _last_id(db)
    item = ShoppingItem(text=data.text.strip(), user_id=user.id)
    usage.count("zakupy")
    db.add(item)
    # Dopisane do listy = nie ma tego w domu
    shopping.not_bought(db, [item], user)
    db.flush()
    item_id, text = item.id, item.text
    _tidy_and_commit(db, user, added_after=last)
    # Taka sama pozycja już była do kupienia - oddajemy tę, która została
    kept = _kept(db, user, item_id, text)
    if kept is None:
        raise HTTPException(409, "Lista zmieniła się w międzyczasie - odśwież ją")
    return to_out(kept)


@router.post("/from-recipe", response_model=ShoppingResult)
def add_from_recipe(data: ShoppingFromRecipe, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)):
    recipe = db.get(Recipe, data.recipe_id)
    if recipe is None:
        raise HTTPException(404, "Nie ma takiego przepisu")
    skipped: list[str] = []
    last = _last_id(db)
    added = shopping.add_recipe(db, recipe, data.factor, data.skip_staples, skipped, user)
    _tidy_and_commit(db, user, added_after=last)
    return ShoppingResult(added=added, skipped=skipped)


@router.post("/from-plan", response_model=ShoppingResult)
def add_from_plan(data: ShoppingFromPlan, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)):
    """Składniki wszystkich przepisów zaplanowanych między `start` a `end` (włącznie)."""
    entries = db.query(MealPlanEntry).filter(MealPlanEntry.day.between(data.start, data.end),
                                             owned(MealPlanEntry.user_id, user)).all()
    skipped: list[str] = []
    added = 0
    last = _last_id(db)
    # Dania, których składniki już dodano (drugie stuknięcie), pomijamy - inaczej ilości by się podwoiły
    new = [e for e in entries if not e.in_shopping]
    for entry in new:
        added += shopping.add_recipe(db, entry.recipe, shopping.plan_factor(entry), data.skip_staples, skipped,
                                     user)
        entry.in_shopping = True
    _tidy_and_commit(db, user, added_after=last)
    return ShoppingResult(added=added, skipped=skipped, already=len(entries) - len(new))


@router.patch("/{item_id}", response_model=ShoppingItemOut)
def update_item(item_id: int, data: ShoppingItemPatch, db: Session = Depends(get_db),
                user: CurrentUser = Depends(current_user)):
    item = _get(db, item_id, user)
    fresh: set[int] = set()
    ha_changes: list[tuple[str, str]] = []
    renamed = False
    if data.checked is not None and data.checked != item.checked:
        item.checked = data.checked
        # Odhaczone = kupione, jest w domu; odznaczone (pomyłka) - znowu nie ma
        if item.checked:
            shopping.bought(db, [item], user)
        else:
            shopping.not_bought(db, [item], user)
        if item.ha_text:
            ha_changes.append((item.ha_text, "completed" if item.checked else "needs_action"))
    if data.text is not None and data.text.strip() and data.text.strip() != item.text:
        rename(item, data.text.strip())
        renamed = True
        # Nowa nazwa liczy się jak dopisanie: ten produkt znika z "Kupione"
        if not item.checked:
            fresh.add(item.id)
    text, ha_text = item.text, item.ha_text
    _tidy_and_commit(db, user, ha_first=ha_changes, fresh_ids=fresh, prefer=item.id)
    kept = _kept(db, user, item_id, text)
    if kept is None:
        raise HTTPException(409, "Lista zmieniła się w międzyczasie - odśwież ją")
    # Po połączeniu wpis w HA mógł przejść na inną pozycję albo zniknąć - zmieniamy nazwę tylko, gdy został
    if renamed and ha_text and kept.ha_text == ha_text:
        _rename_in_ha(db, kept)
    # Po zmianie nazwy promocje dobieramy od nowa
    return to_out(kept, _promos(db))


def _same_ingredient(name: str, text: str) -> bool:
    """Czy nowy tekst to wciąż ten składnik: każde słowo nazwy (bez końcówki) jest w tekście."""
    words = [w[:-1] if len(w) > 3 else w for w in name.lower().split() if len(w) > 1]
    return bool(words) and all(w in text.lower() for w in words)


def rename(item: ShoppingItem, text: str) -> None:
    """Nowy tekst pozycji wpisany ręcznie, np. "Sok z cytryny" -> "Sok z pomarańczy".

    Kolejne przepisy nie dosumowują już do niej ilości (mogłaby wyjść bzdura). Gdy to wciąż ten
    sam składnik ("200 g mąki" -> "1 kg mąki"), zostaje jego nazwa (spiżarnia, "brak" w przepisach);
    inny produkt staje się jak dopisany ręcznie: dział, promocje i nazwa liczą się od nowa z tekstu.
    """
    item.text = text
    item.amount, item.unit = None, ""
    if not _same_ingredient(item.name, text):
        item.name = ""


def _rename_in_ha(db: Session, item: ShoppingItem) -> None:
    """Nowa nazwa w HA, już po zapisie listy. Gdy HA nie odpowie, pozycja pamięta stary wpis."""
    old, new = item.ha_text, item.text
    if not shopping.rename_in_home_assistant(old, new):
        return
    # W czasie rozmowy z HA pozycja mogła zostać usunięta albo zmieniona - wtedy niczego nie nadpisujemy
    db.query(ShoppingItem).filter_by(id=item.id, ha_text=old).update({"ha_text": new})
    db.commit()


@router.delete("/{item_id}", status_code=204)
def delete_item(item_id: int, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)):
    item = _get(db, item_id, user)
    # Najpierw HA (zapis do bazy jeszcze się nie zaczął, więc nikogo nie blokuje): gdyby pozycja
    # zniknęła najpierw z bazy, synchronizacja w tym czasie dopisałaby ją z HA od nowa
    if item.ha_text:
        shopping.update_in_home_assistant([(item.ha_text, "remove")])
    # Tekst w warunku, bo SQLite daje numer skasowanej pozycji następnej dopisanej
    db.query(ShoppingItem).filter_by(id=item_id, text=item.text).delete()
    db.commit()
    _publish(user)


@router.post("/clear", status_code=204)
def clear(only_checked: bool = True, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)):
    """Usuwa odhaczone pozycje (albo wszystkie, gdy only_checked=false).

    Kupione są już w spiżarni - trafiły tam przy odhaczeniu.
    """
    query = _mine(db, user)
    if only_checked:
        query = query.filter(ShoppingItem.checked.is_(True))
    items = query.all()
    # Najpierw HA, potem jeden krótki zapis - jak w delete_item
    shopping.update_in_home_assistant([(i.ha_text, "remove") for i in items if i.ha_text])
    if not only_checked:
        # Cała lista wyczyszczona - plan można znów dodać do zakupów
        db.query(MealPlanEntry).filter(owned(MealPlanEntry.user_id, user)).update({"in_shopping": False})
    # Tylko pozycje z początku: dopisane albo odznaczone, gdy czekaliśmy na HA, zostają
    query.filter(ShoppingItem.id.in_([i.id for i in items])).delete()
    db.commit()
    _publish(user)


@router.post("/send-to-ha", response_model=ShoppingResult, dependencies=[Depends(require_owner)])
def send_to_ha(db: Session = Depends(get_db)):
    """Wysyła do listy "Do zrobienia" w Home Assistant nieodhaczone pozycje, których tam jeszcze nie ma."""
    items = (db.query(ShoppingItem).filter_by(checked=False, ha_text="").filter(ShoppingItem.user_id.is_(None))
             .order_by(ShoppingItem.id).all())
    if not items:
        raise HTTPException(400, "Wszystko z listy już jest w Home Assistant")
    try:
        shopping.send_to_home_assistant(items)
    except shopping.ShoppingError as exc:
        db.commit()  # zapamiętujemy pozycje, które zdążyły trafić do HA
        raise HTTPException(502, str(exc)) from exc
    db.commit()
    return ShoppingResult(added=len(items))
