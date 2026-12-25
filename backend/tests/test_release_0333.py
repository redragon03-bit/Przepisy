"""0.33.3: w nocy czytamy tylko jedną z dwóch wersji tej samej gazetki Biedronki."""

from datetime import date, timedelta

import pytest

from app.database import SessionLocal
from app.models import PromoLeaflet
from app.services import promotions

TODAY = date.today()
KONIEC = TODAY + timedelta(days=5)
ZWYKLA = "Biedronka - gazetka promocyjna Od wtorku od wtorku 22.12 do środy 30.12"
LADA = "Biedronka - gazetka promocyjna Od wtorku, Z ladą tradycyjną od wtorku 22.12 do środy 30.12"
LADA_PONIEDZIALEK = "Biedronka - gazetka promocyjna Od poniedziałku, Z ladą tradycyjną od poniedziałku 28.12 do środy 30.12"


def czytane(*gazetki):
    with SessionLocal() as db:
        for title, end in gazetki:
            db.add(PromoLeaflet(store="Biedronka", title=title, url=f"https://blix.pl/{title}{end}",
                                valid_from=TODAY, valid_to=end, status="done"))
        db.commit()
        return sorted(lf.title for group in promotions._main_leaflets(db, TODAY) for lf in group)


@pytest.mark.parametrize("gazetki, zostaje", [
    ([(LADA, KONIEC), (ZWYKLA, KONIEC)], [ZWYKLA]),
    ([(LADA, KONIEC)], [LADA]),  # tylko wersja z ladą - czytamy ją
    ([(LADA, KONIEC), (ZWYKLA, TODAY)], [ZWYKLA, LADA]),  # inne daty to inna gazetka
    ([(LADA_PONIEDZIALEK, KONIEC), (ZWYKLA, KONIEC)], [LADA_PONIEDZIALEK, ZWYKLA]),  # inna nazwa też
], ids=["para", "sama-lada", "inne-daty", "inna-nazwa"])
def test_jedna_z_pary_gazetek(client, gazetki, zostaje):
    assert czytane(*gazetki) == sorted(zostaje)
