"""Te same przypadki co w aplikacji (frontend/src/lib/wspolne.test.ts), z pliku testdata/wspolne-przypadki.json.

Dopasowanie "W domu", przeliczanie porcji i dopasowanie promocji są napisane dwa razy (Python i TypeScript).
Wspólny plik pilnuje, żeby obie strony liczyły tak samo.
"""

import json
from pathlib import Path

import pytest

from app.services.ingredients import similar
from app.services.matching import in_stock, same_product
from app.services.promotions import details_fit, matches, name_fits
from app.services.shopping import scale_text

CASES = json.loads((Path(__file__).parents[2] / "testdata" / "wspolne-przypadki.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", CASES["w_domu"], ids=lambda c: f"{c['w_domu']}->{c['skladnik']}")
def test_w_domu(case):
    assert in_stock(case["w_domu"], case["skladnik"], case.get("zawsze", [])) is case["jest"]


@pytest.mark.parametrize("case", CASES["podobne_nazwy"], ids=lambda c: f"{c['a']}~{c['b']}")
def test_podobne_nazwy(case):
    assert similar(case["a"], case["b"]) is case["podobne"]
    assert similar(case["b"], case["a"]) is case["podobne"]


@pytest.mark.parametrize("case", CASES["porcje"], ids=lambda c: f"{c['tekst']}x{c['razy']}")
def test_porcje(case):
    assert scale_text(case["tekst"], case["ilosc"], case["razy"]) == case["wynik"]


@pytest.mark.parametrize("case", CASES["promocje"], ids=lambda c: f"{c['promocja']}~{c['skladnik']}")
def test_promocje(case):
    assert matches(case["promocja"], case["skladnik"]) is case["pasuje"]


@pytest.mark.parametrize("case", CASES["nazwa_z_gazetki"], ids=lambda c: f"{c['produkt']}~{c['skladnik']}")
def test_nazwa_z_gazetki(case):
    assert name_fits(case["produkt"], case["skladnik"]) is case["pasuje"]


@pytest.mark.parametrize("case", CASES["dokladniejszy_skladnik"], ids=lambda c: f"{c['produkt']}~{c['skladnik']}")
def test_dokladniejszy_skladnik(case):
    assert details_fit(case["produkt"], case["promocja"], case["skladnik"]) is case["pasuje"]


@pytest.mark.parametrize("case", CASES["ten_sam_produkt_serwer"], ids=lambda c: f"{c['a']}={c['b']}")
def test_ten_sam_produkt(case):
    assert same_product(case["a"], case["b"]) is case["ten_sam"]
