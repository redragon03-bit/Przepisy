"""Czat z asystentem kulinarnym: "mam ochotę na...", "zaproponuj coś bez ryżu".

AI widzi listę zapisanych przepisów i spiżarnię, a gdy pytasz o promocje - produkty z gazetek. Poleca przepisy z bazy,
a gdy nic nie pasuje - wymyśla nowy, który można zapisać jednym przyciskiem.
Rozmowy nie zapisujemy w bazie - frontend przy każdej wiadomości odsyła jej historię (ostatnie 40 wiadomości).
"""

import json
import re
from datetime import date

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy.orm import Session

from ..auth import CurrentUser, current_user, require_auth
from ..database import SessionLocal, fold, get_db
from ..models import Ingredient, Recipe
from ..schemas import ChatIn, ChatMessage, ChatOut, ChatSaveIn, RecipeOut
from ..services import ai, importer, promotions
from ..services.categories import category_names
from ..services.kitchen import Marks
from ..services.shopping import pantry_text
from .promotions import promo_lines
from .recipes import to_out, to_summary

router = APIRouter(prefix="/api/chat", tags=["czat"], dependencies=[Depends(require_auth)])

WEEKDAYS = ["poniedziałek", "wtorek", "środa", "czwartek", "piątek", "sobota", "niedziela"]


def recipe_line(recipe: Recipe, marks: Marks) -> str:
    """Jedna krótka linijka o przepisie dla AI, np. '12. Pierogi [Obiad] 90 min, ulubiony: mąka, ser, ziemniak'.

    Lista trafia do AI przy każdej wiadomości, więc jest jak najkrótsza: bez podstawowych
    produktów (sól, olej...) i najwyżej 5 składników. Długie zapytania odpowiadały za wolno
    i nie mieściły się w darmowych limitach Groq.
    """
    details = []
    if recipe.total_minutes:
        details.append(f"{recipe.total_minutes} min")
    if marks.favorite(recipe):
        details.append("ulubiony")
    if rating := marks.rating(recipe):
        details.append(f"ocena {rating}/5")
    if cooked := marks.cooked_count(recipe):
        details.append(f"ugotowany {cooked}×")
    names = [ri.ingredient.name for ri in recipe.ingredients if not ri.ingredient.is_staple][:5]
    categories = ", ".join(c.name for c in recipe.categories)
    head = f"{recipe.id}. {recipe.title}" + (f" [{categories}]" if categories else "")
    return f"{head} {', '.join(details)}: {', '.join(names)}".replace("  ", " ")


def _staple_names(db: Session) -> list[str]:
    return [i.name for i in db.query(Ingredient).filter_by(is_staple=True).order_by(Ingredient.name)]


# Tyle przepisów najwyżej widzi AI. Przy dużej bazie pełna lista nie mieści się
# w darmowych limitach (Groq: 8 tys. tokenów na minutę) i spowalnia odpowiedź.
MAX_CHAT_RECIPES = 60


def _relevant(recipes: list[Recipe], messages: list[ChatMessage], marks: Marks) -> list[Recipe]:
    """Przepisy najbardziej pasujące do rozmowy (słowa z wiadomości), potem ulubione i najlepiej ocenione."""
    if len(recipes) <= MAX_CHAT_RECIPES:
        return recipes
    # Pierwsze 5 liter wystarcza na polską odmianę: "słodkiego" i "słodkie" -> "slodk"
    stems = {word[:5] for m in messages if m.role == "user" for word in fold(m.text).split() if len(word) >= 3}

    def score(recipe: Recipe) -> tuple:
        text = fold(" ".join([recipe.title, *(c.name for c in recipe.categories),
                              *(ri.ingredient.name for ri in recipe.ingredients)]))
        return (sum(stem in text for stem in stems), marks.favorite(recipe), marks.rating(recipe) or 0,
                marks.cooked_count(recipe))

    chosen = sorted(recipes, key=score, reverse=True)[:MAX_CHAT_RECIPES]
    return sorted(chosen, key=lambda r: r.title)


# Słowa, po których czat dostaje listę promocji (bez nich jej nie wysyłamy - darmowe limity AI)
PROMO_WORDS = re.compile(r"promoc|promk|gazetk|okazj|przecen|\btani|\btaniej")


def _promotions(db: Session, messages: list[ChatMessage]) -> list[str]:
    """Produkty spożywcze w promocji, gdy rozmowa jest o promocjach albo o konkretnym sklepie."""
    asked = fold(" ".join(m.text for m in messages if m.role == "user"))
    promos = [p for p in promotions.current(db) if p.ingredient]
    stores = {p.leaflet.store for p in promos}
    # Początek nazwy, bo odmiana: "w Biedronce", "z Kauflandu"
    named = {s for s in stores if fold(s)[:6] in asked}
    if not promos or not (named or PROMO_WORDS.search(asked)):
        return []
    if named:
        promos = [p for p in promos if p.leaflet.store in named]
    return ["", "Produkty w promocji w tym tygodniu (z gazetek, z cenami):", promo_lines(promos)]


def _context(db: Session, messages: list[ChatMessage], marks: Marks) -> str:
    every = db.query(Recipe).order_by(Recipe.title).all()
    recipes = _relevant(every, messages, marks)
    today = date.today()
    return "\n".join([
        f"Dziś: {WEEKDAYS[today.weekday()]}, {today}",
        "Przepisy użytkownika:" if len(recipes) == len(every)
        else f"Przepisy użytkownika (najbardziej pasujące {len(recipes)} z {len(every)}):",
        *([recipe_line(r, marks) for r in recipes] or ["(brak)"]),
        "",
        # Spiżarnia to tylko to, co użytkownik zaznaczył - nie wszystko, co ma w domu
        "Zaznaczone w spiżarni (lista niepełna): " + pantry_text(db, marks.user),
        "Podstawowe produkty, które zwykle są w domu: " + (", ".join(_staple_names(db)) or "nie podano"),
        "Kategorie: " + ", ".join(category_names(db)),
        *_promotions(db, messages),
    ])


def _conversation(messages: list[ChatMessage]) -> str:
    lines = []
    for message in messages:
        who = "Użytkownik" if message.role == "user" else "Asystent"
        lines.append(f"{who}: {message.text}")
        if message.recipe:
            recipe = json.dumps(message.recipe.model_dump(), ensure_ascii=False)
            lines.append(f"(Asystent zaproponował przepis: {recipe})")
    return "\n".join(lines)


@router.post("", response_model=ChatOut)
def chat(data: ChatIn, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)):
    marks = Marks(db, user)
    try:
        answer = ai.chat(_context(db, data.messages, marks), _conversation(data.messages))
    except ai.AiError as exc:
        raise HTTPException(502, str(exc)) from exc
    # AI może podać nieistniejący numer - takie pomijamy
    recipes = [r for r in (db.get(Recipe, i) for i in answer.recipe_ids[:3]) if r is not None]
    return ChatOut(text=answer.text, recipes=[to_summary(r, marks) for r in recipes], new_recipe=answer.new_recipe)


def _find_image(recipe_id: int) -> None:
    with SessionLocal() as db:
        recipe = db.get(Recipe, recipe_id)
        if recipe is not None:
            importer.add_missing_images(db, [recipe])


@router.post("/save", response_model=RecipeOut, status_code=201)
def save(data: ChatSaveIn, background: BackgroundTasks, db: Session = Depends(get_db),
         user: CurrentUser = Depends(current_user)):
    """Zapisuje przepis wymyślony przez AI; zdjęcie szukamy w tle."""
    recipe = importer.save_ai_recipe(db, data.recipe, "ai", "", [], lambda _source: None)
    recipe.created_by = user.id
    db.commit()
    background.add_task(_find_image, recipe.id)
    return to_out(recipe, Marks(db, user))
