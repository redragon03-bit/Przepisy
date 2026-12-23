// Testy dopisywania kilku pozycji naraz: npm test
import assert from "node:assert/strict";
import { test } from "node:test";
import { itemsWord, splitItems } from "./shopping.ts";

test("kilka pozycji w jednym wpisie", () => {
  assert.deepEqual(splitItems("mleko, chleb, masło"), ["mleko", "chleb", "masło"]);
  assert.deepEqual(splitItems("mleko\nchleb\n\n masło "), ["mleko", "chleb", "masło"]);
  assert.deepEqual(splitItems("jajka; pomidory"), ["jajka", "pomidory"]);
  assert.deepEqual(splitItems("mleko 3,2%, chleb"), ["mleko 3,2%", "chleb"]);
  assert.deepEqual(splitItems("papier do pieczenia"), ["papier do pieczenia"]);
  assert.deepEqual(splitItems(" , ,"), []);
  assert.deepEqual(splitItems("pomidory, 1 kg, chleb"), ["pomidory, 1 kg", "chleb"]);
  assert.deepEqual(splitItems("- mleko\n- chleb\n1. masło\n2) jajka"), ["mleko", "chleb", "masło", "jajka"]);
});

test("odmiana słowa pozycja", () => {
  assert.equal(itemsWord(1), "pozycja");
  assert.equal(itemsWord(3), "pozycje");
  assert.equal(itemsWord(5), "pozycji");
  assert.equal(itemsWord(12), "pozycji");
  assert.equal(itemsWord(22), "pozycje");
});
