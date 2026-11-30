// Testy czyszczenia danych osoby w telefonie: npm test
import assert from "node:assert/strict";
import { test } from "node:test";
import { claimPersonal, forgetPersonal } from "./personalData.ts";

function pamiec(start: Record<string, string> = {}) {
  const dane = new Map(Object.entries(start));
  return {
    get length() {
      return dane.size;
    },
    key: (i: number) => [...dane.keys()][i] ?? null,
    getItem: (k: string) => dane.get(k) ?? null,
    setItem: (k: string, v: string) => void dane.set(k, v),
    removeItem: (k: string) => void dane.delete(k),
    dane,
  };
}

test("wylogowanie usuwa dane osoby, a zostawia ustawienia telefonu", () => {
  const p = pamiec({
    "shopping-queue": "[1]",
    "screen-cache:plan": "{}",
    "screen-cache:promo-status": "{}",
    timers: "[]",
    "plan-suggestion": "{}",
    "ui-theme": "ciemny",
    "ui-scale": "110",
    "read-aloud": "1",
    "personal-owner": "",
  });
  forgetPersonal(p);
  assert.deepEqual([...p.dane.keys()].sort(), ["read-aloud", "ui-scale", "ui-theme"]);
});

test("ta sama osoba po wygaśnięciu sesji nie traci niewysłanych zakupów", () => {
  const p = pamiec({ "personal-owner": "", "shopping-queue": "[1]" });
  assert.equal(claimPersonal(p, ""), false);
  assert.equal(p.getItem("shopping-queue"), "[1]");
});

test("inna osoba na tym telefonie nie widzi cudzych danych", () => {
  const p = pamiec({ "personal-owner": "", "shopping-items": "[mleko]", "chat-messages": "[]" });
  assert.equal(claimPersonal(p, "Zosia"), true);
  assert.equal(p.getItem("shopping-items"), null);
  assert.equal(p.getItem("chat-messages"), null);
  assert.equal(p.getItem("personal-owner"), "Zosia");
});

test("pierwsze uruchomienie po aktualizacji niczego nie kasuje", () => {
  const p = pamiec({ "shopping-queue": "[1]" });
  assert.equal(claimPersonal(p, "Łucja"), false);
  assert.equal(p.getItem("shopping-queue"), "[1]");
  assert.equal(p.getItem("personal-owner"), "Łucja");
});
