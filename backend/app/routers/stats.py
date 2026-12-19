"""Statystyki korzystania z aplikacji (Ustawienia → Konto i domownicy → Statystyki).

Widzi je tylko właściciel. Przepisy, gotowanie i plan liczymy z danych, które aplikacja
ma od dawna; czas, ekrany, AI i zakupy - z tabel services/usage.py (od wydania 0.31.0).
"""

from collections import defaultdict
from datetime import date, datetime, time

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..auth import owner_name, require_owner
from ..database import get_db
from ..models import AiUsage, CookLogEntry, MealPlanEntry, Recipe, UsageActivity, UsageCount, User
from ..schemas import AccountStats, AiProviderStat, StatCount, TopRecipe, UsageStats
from ..services import usage

router = APIRouter(prefix="/api/stats", tags=["statystyki"], dependencies=[Depends(require_owner)])

SOURCES = {"url": "z linku", "image": "ze zdjęcia", "text": "z tekstu", "ai": "z czatu", "manual": "ręcznie"}


def _owned(column, account: int):
    return column.is_(None) if account == usage.OWNER else column == account


def _counts(pairs: dict[str, int], labels: dict[str, str]) -> list[StatCount]:
    return [StatCount(key=key, label=labels.get(key, key), count=n)
            for key, n in sorted(pairs.items(), key=lambda item: -item[1]) if n > 0]


def _account_stats(db: Session, account: int, name: str, start: date | None) -> AccountStats:
    start_at = datetime.combine(start, time.min) if start else None

    def after(column, value):
        return [column >= value] if value is not None else []

    activity = db.query(UsageActivity).filter(UsageActivity.account == account,
                                              *after(UsageActivity.day, start)).all()
    counts: dict[str, int] = defaultdict(int)
    for key, n in db.query(UsageCount.key, func.sum(UsageCount.count)).filter(
            UsageCount.account == account, *after(UsageCount.day, start)).group_by(UsageCount.key):
        counts[key] = int(n or 0)
    screens = {key.removeprefix("ekran:"): n for key, n in counts.items() if key.startswith("ekran:")}

    ai_rows = db.query(AiUsage).filter(AiUsage.account == account, *after(AiUsage.day, start)).all()
    features: dict[str, int] = defaultdict(int)
    providers: dict[str, AiProviderStat] = {}
    for row in ai_rows:
        features[row.feature] += row.calls
        stat = providers.setdefault(row.provider, AiProviderStat(
            provider=row.provider, calls=0, failures=0, rate_limited=0, tokens_in=0, tokens_out=0))
        stat.calls += row.calls
        stat.failures += row.failures
        stat.rate_limited += row.rate_limited
        stat.tokens_in += row.tokens_in
        stat.tokens_out += row.tokens_out

    recipes_by_source: dict[str, int] = {}
    cooked = 0
    top: list[TopRecipe] = []
    plan_days = 0
    if account != usage.BACKGROUND:
        recipes_by_source = dict(db.query(Recipe.source_type, func.count(Recipe.id)).filter(
            _owned(Recipe.created_by, account), *after(Recipe.created_at, start_at)).group_by(Recipe.source_type).all())
        cook_filter = [_owned(CookLogEntry.user_id, account), *after(CookLogEntry.cooked_at, start_at)]
        cooked = db.query(func.count(CookLogEntry.id)).filter(*cook_filter).scalar() or 0
        top = [TopRecipe(id=rid, title=title, count=n) for rid, title, n in db.query(
            Recipe.id, Recipe.title, func.count(CookLogEntry.id).label("n")).join(
            CookLogEntry, CookLogEntry.recipe_id == Recipe.id).filter(*cook_filter).group_by(Recipe.id).order_by(
            func.count(CookLogEntry.id).desc(), Recipe.title).limit(3)]
        # Dni z planem do dziś (zaplanowane na przyszłość jeszcze się nie liczą)
        plan_filter = [_owned(MealPlanEntry.user_id, account), *after(MealPlanEntry.day, start),
                       MealPlanEntry.day <= date.today()]
        plan_days = db.query(func.count(func.distinct(MealPlanEntry.day))).filter(*plan_filter).scalar() or 0

    providers_list = sorted(providers.values(), key=lambda p: -(p.calls + p.failures + p.rate_limited))
    return AccountStats(
        account=account,
        name=name,
        active_days=sum(1 for a in activity if a.seconds > 0),
        minutes=round(sum(a.seconds for a in activity) / 60),
        last_seen=max((a.last_seen for a in activity), default=None),
        recipes_added=sum(recipes_by_source.values()),
        recipes_by_source=_counts(recipes_by_source, SOURCES),
        cooked=cooked,
        top_cooked=top,
        ai_calls=sum(p.calls for p in providers_list),
        ai_failures=sum(p.failures for p in providers_list),
        ai_rate_limited=sum(p.rate_limited for p in providers_list),
        ai_tokens=sum(p.tokens_in + p.tokens_out for p in providers_list),
        ai_features=_counts(features, usage.AI_FEATURES),
        ai_providers=providers_list,
        screens=_counts(screens, usage.SCREENS),
        shopping_added=counts.get("zakupy", 0),
        plan_days=plan_days,
    )


@router.get("", response_model=UsageStats)
def get_stats(days: int = Query(30, ge=0, le=3660), db: Session = Depends(get_db)):
    """Kto ile i jak korzysta: dla każdego konta plus osobno AI zużyte przez aplikację w tle."""
    usage.flush()
    start = usage.since(days)
    people = [(usage.OWNER, owner_name())] + [(u.id, u.name) for u in db.query(User).order_by(User.name)]
    accounts = [_account_stats(db, account, name, start) for account, name in people]
    background = _account_stats(db, usage.BACKGROUND, "Aplikacja w tle", start)
    if background.ai_calls or background.ai_failures or background.ai_rate_limited:
        accounts.append(background)
    firsts = [db.query(func.min(model.day)).scalar() for model in (UsageActivity, UsageCount, AiUsage)]
    tracking = min((d for d in firsts if d is not None), default=None)
    return UsageStats(days=days, since=start, tracking_since=tracking, accounts=accounts)
