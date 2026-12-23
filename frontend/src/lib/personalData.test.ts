// Testy czyszczenia danych osoby w telefonie: npm test
import assert from "node:assert/strict";
import { test } from "node:test";
import { claimPersonal, forgetPersonal, personId } from "./personalData.ts";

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

const WLASCICIEL = personId({ authenticated: true, is_owner: true });
const ZOSIA = personId({ authenticated: true, is_owner: false, user_id: 7 });

test("wylogowanie usuwa dane osoby, a zostawia ustawienia telefonu", () => {
  const p = pamiec({
    "shopping-queue": "[1]",
    "screen-cache:plan": "{}",
    "screen-cache:promo-status": "{}",
    timers: "[]",
    "plan-suggestion": "{}",
    "recipe-draft": "{}",
    "recipe-draft-12": "{}",
    "cooking-step-12": "3",
    "checked-ingredients-12": "[]",
    "checked-steps-12": "[]",
    "ui-theme": "ciemny",
    "ui-scale": "110",
    "read-aloud": "1",
    "personal-owner": WLASCICIEL,
  });
  const sesja = pamiec({ "recipes-list": "{}", "chat-messages": "[]", inne: "1" });
  forgetPersonal(p, sesja);
  assert.deepEqual([...p.dane.keys()].sort(), ["read-aloud", "ui-scale", "ui-theme"]);
  assert.deepEqual([...sesja.dane.keys()], ["inne"]);
});

test("ta sama osoba po wygaśnięciu sesji nie traci niewysłanych zakupów", () => {
  const p = pamiec({ "personal-owner": WLASCICIEL, "shopping-queue": "[1]" });
  assert.equal(claimPersonal(p, pamiec(), WLASCICIEL), false);
  assert.equal(p.getItem("shopping-queue"), "[1]");
});

test("inna osoba na tym telefonie nie widzi cudzych danych", () => {
  const p = pamiec({ "personal-owner": WLASCICIEL, "shopping-items": "[mleko]", "chat-messages": "[]" });
  const sesja = pamiec({ "chat-messages": "[]" });
  assert.equal(claimPersonal(p, sesja, ZOSIA), true);
  assert.equal(p.getItem("shopping-items"), null);
  assert.equal(p.getItem("chat-messages"), null);
  assert.equal(sesja.getItem("chat-messages"), null);
  assert.equal(p.getItem("personal-owner"), "user:7");
});

test("spóźniony zapis po wylogowaniu nie trafia do następnej osoby", () => {
  const zapis = JSON.stringify({ authenticated: false });
  const p = pamiec({ "auth-status": zapis, "shopping-items": "[mleko]", timers: "[]" });
  assert.equal(claimPersonal(p, pamiec(), ZOSIA), true);
  assert.equal(p.getItem("shopping-items"), null);
  // Zapamiętany ekran w IndexedDB (stamtąd usuwa go forgetOfflineData)
  const q = pamiec({ "auth-status": zapis });
  assert.equal(claimPersonal(q, pamiec(), ZOSIA, pamiec({ "screen-cache:plan-weeks": "[{}]" })), true);
  // Czysty telefon - bez zbędnego przeładowania po zalogowaniu
  const r = pamiec({ "auth-status": zapis, timers: "[]", "ui-theme": "ciemny" });
  assert.equal(claimPersonal(r, pamiec({ inne: "1" }), ZOSIA, pamiec()), false);
});

test("pierwsze uruchomienie po aktualizacji: właściciel danych z zapamiętanego logowania", () => {
  const zapis = JSON.stringify({ authenticated: true, is_owner: true, user_name: "Darek" });
  // Ten sam właściciel - nic nie ginie
  const p = pamiec({ "auth-status": zapis, "shopping-queue": "[1]" });
  assert.equal(claimPersonal(p, pamiec(), WLASCICIEL), false);
  assert.equal(p.getItem("shopping-queue"), "[1]");
  // Jako pierwsza loguje się inna osoba - dane właściciela znikają
  const q = pamiec({ "auth-status": zapis, "shopping-queue": "[1]" });
  assert.equal(claimPersonal(q, pamiec(), ZOSIA), true);
  assert.equal(q.getItem("shopping-queue"), null);
});

test("stary zapis domownika bez numeru konta niczego nie kasuje", () => {
  const zapis = JSON.stringify({ authenticated: true, is_owner: false, user_name: "Łucja" });
  const p = pamiec({ "auth-status": zapis, "shopping-queue": "[1]" });
  assert.equal(claimPersonal(p, pamiec(), "user:3"), false);
  assert.equal(p.getItem("shopping-queue"), "[1]");
});

test("zmiana nazwy konta nie zmienia osoby", () => {
  assert.equal(personId({ authenticated: true, is_owner: false, user_id: 7 }), "user:7");
  assert.equal(personId({ authenticated: true, is_owner: true, user_id: null }), "owner");
});
