import assert from "node:assert/strict";
import { test } from "node:test";
import { screenKey } from "./screen.ts";

test("screenKey: ekran z adresu, jak w SCREENS na serwerze", () => {
  const cases: [string, string][] = [
    ["/", "przepisy"],
    ["/przepis/12", "przepis"],
    ["/przepis/12/edytuj", "edycja"],
    ["/przepis/12/gotuj", "gotowanie"],
    ["/nowy", "edycja"],
    ["/zakupy", "zakupy"],
    ["/co-ugotowac", "co-ugotowac"],
    ["/ustawienia/konto", "ustawienia"],
  ];
  for (const [path, key] of cases) assert.equal(screenKey(path), key, path);
});
