// Testy skali wyglądu: npm test
import assert from "node:assert/strict";
import { test } from "node:test";
import { clampScale, DEFAULT_SCALES, parseScales, scalesSummary } from "./uiScale.ts";

test("skala co 5% w granicach 50-200", () => {
  assert.equal(clampScale(93), 95);
  assert.equal(clampScale(10), 50);
  assert.equal(clampScale(400), 200);
});

test("zapis z telefonu: brakujące i zepsute wartości = domyślne", () => {
  assert.deepEqual(parseScales(null), DEFAULT_SCALES);
  assert.deepEqual(parseScales("{zepsute"), DEFAULT_SCALES);
  const s = parseScales(JSON.stringify({ title: 90, list: "duże", space: 77 }));
  assert.equal(s.title, 90);
  assert.equal(s.list, DEFAULT_SCALES.list);
  assert.equal(s.space, 75);
});

test("opis ustawień pokazuje tylko zmiany", () => {
  assert.equal(scalesSummary(DEFAULT_SCALES), "wszystko domyślne");
  assert.equal(scalesSummary({ ...DEFAULT_SCALES, title: 100, space: 80 }), "Tytuły 100% · Odstępy 80%");
});

test("domyślne wielkości: mniejszy tekst, ale wszystko w granicach i co 5%", () => {
  for (const value of Object.values(DEFAULT_SCALES)) assert.equal(clampScale(value), value);
  assert.equal(DEFAULT_SCALES.title, 90);
  assert.equal(DEFAULT_SCALES.body, 85);
});

test("zapis samych 100% sprzed 0.31.2 = nowe domyślne, ale jedna zmieniona grupa zostaje wyborem", () => {
  const allHundred = JSON.stringify(Object.fromEntries(Object.keys(DEFAULT_SCALES).map((k) => [k, 100])));
  assert.deepEqual(parseScales(allHundred), DEFAULT_SCALES);
  const s = parseScales(JSON.stringify({ title: 100, body: 110 }));
  assert.equal(s.title, 100);
  assert.equal(s.body, 110);
});
