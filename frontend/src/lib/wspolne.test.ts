// Te same przypadki co na serwerze (backend/tests/test_wspolne_przypadki.py), z pliku
// testdata/wspolne-przypadki.json: dopasowanie "W domu", porcje i promocje muszą liczyć tak samo. npm test
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { detailsFit, nameFits, promoMatches } from "./promo.ts";
import { scaleText } from "./scale.ts";
import { inStock, sameProduct } from "./similar.ts";

const cases = JSON.parse(readFileSync(new URL("../../../testdata/wspolne-przypadki.json", import.meta.url), "utf-8"));

test("W domu: te same przypadki co na serwerze", () => {
  for (const c of cases.w_domu) {
    assert.equal(inStock(c.w_domu, c.skladnik, c.zawsze ?? []), c.jest, `${c.w_domu.join(", ")} -> ${c.skladnik}`);
  }
});

test("podobne nazwy: te same przypadki co na serwerze", () => {
  for (const c of cases.podobne_nazwy) {
    assert.equal(sameProduct(c.a, c.b), c.podobne, `${c.a} ~ ${c.b}`);
    assert.equal(sameProduct(c.b, c.a), c.podobne, `${c.b} ~ ${c.a}`);
  }
});

test("porcje: te same przypadki co na serwerze", () => {
  for (const c of cases.porcje) {
    assert.equal(scaleText(c.tekst, c.ilosc, c.razy), c.wynik, `${c.tekst} ×${c.razy}`);
  }
});

test("promocje: te same przypadki co na serwerze", () => {
  for (const c of cases.promocje) assert.equal(promoMatches(c.promocja, c.skladnik), c.pasuje, `${c.promocja} ~ ${c.skladnik}`);
  for (const c of cases.nazwa_z_gazetki) assert.equal(nameFits(c.produkt, c.skladnik), c.pasuje, `${c.produkt} ~ ${c.skladnik}`);
  for (const c of cases.dokladniejszy_skladnik) {
    assert.equal(detailsFit(c.produkt, c.promocja, c.skladnik), c.pasuje, `${c.produkt} ~ ${c.skladnik}`);
  }
});
