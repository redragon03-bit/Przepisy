import { APIRequestContext, expect, Locator, Page, request, Route, test } from "@playwright/test";
import { readFileSync } from "node:fs";

// Główne ścieżki aplikacji na ekranie telefonu. Dane tworzymy przez API (szybciej niż klikając).
let server: APIRequestContext;

async function addRecipe(title: string, ingredients: string[], steps: string[], extra: object = {}) {
  // Po nieudanym teście Playwright uruchamia beforeAll jeszcze raz - nie dublujemy przepisów
  const existing = (await (await server.get("/api/recipes", { params: { q: title } })).json()) as { id: number; title: string }[];
  const same = existing.find((r) => r.title === title);
  if (same) return same;
  const response = await server.post("/api/recipes", {
    data: { title, servings: "4 porcje", ingredients: ingredients.map((text) => ({ text, name: "" })), steps: steps.map((text) => ({ text })), ...extra },
  });
  expect(response.ok()).toBeTruthy();
  return (await response.json()) as { id: number };
}

// Dane offline aplikacji w IndexedDB (lib/offlineStore.ts): odczyt i usunięcie jednego klucza
async function offlineData(page: Page, key: string, remove = false): Promise<string | null> {
  return page.evaluate(
    ([k, del]) =>
      new Promise<string | null>((resolve) => {
        const req = indexedDB.open("smocza-strawa", 1);
        req.onerror = () => resolve(null);
        req.onsuccess = () => {
          const tx = req.result.transaction("dane", del ? "readwrite" : "readonly");
          const get = tx.objectStore("dane").get(k);
          get.onsuccess = () => {
            if (del) tx.objectStore("dane").delete(k);
            tx.oncomplete = () => {
              req.result.close();
              resolve((get.result as string | undefined) ?? null);
            };
          };
        };
      }),
    [key, remove] as const,
  );
}

// Teksty listy zakupów na serwerze
async function shoppingTexts(): Promise<string[]> {
  return ((await (await server.get("/api/shopping")).json()) as { text: string }[]).map((i) => i.text).sort();
}

// Lista zakupów z podanych pozycji, otwarta na telefonie
async function openShopping(page: Page, texts: string[]) {
  await server.post("/api/shopping/clear", { params: { only_checked: "false" } });
  for (const text of texts) await server.post("/api/shopping", { data: { text } });
  await login(page);
  await page.getByRole("link", { name: "Zakupy" }).click();
  await expect(page.getByPlaceholder("Dopisz, np. papier do pieczenia")).toBeVisible();
  await expect(page.locator(".swipe-row")).toHaveCount(texts.length);
}

async function addItem(page: Page, text: string) {
  await page.getByPlaceholder("Dopisz, np. papier do pieczenia").fill(text);
  await page.getByRole("button", { name: "Dodaj", exact: true }).click();
}

// Wolna sieć: odpowiedź czeka na `late`, a przychodzi po wywołaniu release()
function slowNetwork() {
  let release = () => {};
  const late = new Promise<void>((resolve) => (release = resolve));
  return { late, release };
}

async function login(page: Page) {
  await page.goto("/");
  await page.getByPlaceholder("Hasło").fill("test");
  await page.getByRole("button", { name: "Zaloguj" }).click();
  await expect(page.getByRole("heading", { name: "Przepisy" })).toBeVisible();
}

test.beforeAll(async ({ baseURL }) => {
  server = await request.newContext({ baseURL, extraHTTPHeaders: { "X-App-Password": "test" } });
  await addRecipe("Żurek śląski", ["500 g kiełbasy białej", "1 l zakwasu"], ["Gotuj kiełbasę 20 min.", "Wlej 1 l zakwasu."], { categories: ["Zupa"] });
  await addRecipe("Naleśniki", ["200 g mąki pszennej", "2 jajka", "500 ml mleka"], ["Wymieszaj 200 g mąki z mlekiem.", "Smaż 2 min z każdej strony."]);
  await addRecipe("Sałatka grecka", ["2 pomidory", "1 ogórek", "200 g fety"], ["Pokrój warzywa."]);
});

test.afterAll(async () => {
  await server.dispose();
});

test("szukanie bez ogonków i powrót do listy z zachowanym filtrem", async ({ page }) => {
  await login(page);
  await page.getByPlaceholder("Szukaj w przepisach…").fill("zurek");
  await expect(page.locator(".grid .card")).toHaveCount(1);
  await expect(page.locator(".grid .card")).toContainText("Żurek śląski");

  // Szukanie po składniku
  await page.getByPlaceholder("Szukaj w przepisach…").fill("feta");
  await expect(page.locator(".grid .card")).toHaveCount(1);
  await expect(page.locator(".grid .card")).toContainText("Sałatka grecka");
  await page.locator(".grid .card").first().click();
  await expect(page.getByRole("heading", { name: "Sałatka grecka" })).toBeVisible();
  await page.getByRole("button", { name: "‹ Wróć" }).click();
  await expect(page.getByPlaceholder("Szukaj w przepisach…")).toHaveValue("feta");

  // Przycisk × czyści pole i znika
  await page.getByRole("button", { name: "Wyczyść wyszukiwanie" }).click();
  await expect(page.getByPlaceholder("Szukaj w przepisach…")).toHaveValue("");
  await expect(page.getByRole("button", { name: "Wyczyść wyszukiwanie" })).toHaveCount(0);
  await expect(page.locator(".grid .card")).not.toHaveCount(1);

  // Szukanie w krokach przepisu
  await page.getByPlaceholder("Szukaj w przepisach…").fill("pokroj");
  await expect(page.locator(".grid .card")).toHaveCount(1);
  await expect(page.locator(".grid .card")).toContainText("Sałatka grecka");
});

test("szukanie: spóźniona odpowiedź na poprzednie słowo nie podmienia wyników", async ({ page }) => {
  await login(page);
  const search = page.getByPlaceholder("Szukaj w przepisach…");
  // Wolna sieć: odpowiedź na „feta” przychodzi dopiero po wynikach dla „żurek”
  const { late, release } = slowNetwork();
  let answered = false;
  await page.route(/\/api\/recipes\?q=feta/, async (route) => {
    const response = await route.fetch();
    await late;
    await route.fulfill({ response });
    answered = true;
  });
  const asked = page.waitForRequest(/\/api\/recipes\?q=feta/);
  await search.fill("feta");
  await asked;
  await search.fill("żurek");
  await expect(page.locator(".grid .card")).toHaveCount(1);
  await expect(page.locator(".grid .card")).toContainText("Żurek śląski");
  release();
  await expect.poll(() => answered).toBe(true);
  await page.waitForTimeout(300);
  await expect(page.locator(".grid .card")).toHaveCount(1);
  await expect(page.locator(".grid .card")).toContainText("Żurek śląski");
});

test("przewodnik „Jak używać” pod „Więcej”", async ({ page }) => {
  await login(page);
  await page.getByRole("button", { name: "Więcej" }).click();
  await page.getByRole("link", { name: "Jak używać" }).click();
  await expect(page.getByRole("heading", { name: "Jak używać" })).toBeVisible();
  // Tematy zwinięte - widać wszystkie tytuły, treść po stuknięciu
  const cooking = page.locator("details.help-section", { hasText: "Tryb gotowania" });
  await expect(cooking.locator("summary")).toBeVisible();
  await expect(cooking.locator(".help-list")).toBeHidden();
  // Wszystkie tematy mieszczą się na jednym ekranie iPhone'a, nad dolnym paskiem
  const lastBottom = await page.locator("details.help-section").last().evaluate((el) => el.getBoundingClientRect().bottom);
  const tabBarTop = await page.getByRole("button", { name: "Więcej" }).evaluate((el) => el.closest("nav")!.getBoundingClientRect().top);
  expect(lastBottom).toBeLessThanOrEqual(tabBarTop);
  await cooking.locator("summary").click();
  await expect(cooking.locator(".help-list")).toBeVisible();
});

test("menu ⋯ na przepisie, przeliczanie ilości w krokach i minutnik na innych ekranach", async ({ page }) => {
  await login(page);
  await page.locator(".grid .card", { hasText: "Naleśniki" }).click();
  // Na dole przepisu został tylko jeden przycisk akcji
  await expect(page.locator(".recipe .actions button")).toHaveCount(1);

  await page.getByRole("button", { name: "Więcej porcji" }).click();
  await page.getByRole("button", { name: "Więcej porcji" }).click();
  await page.getByRole("button", { name: "Więcej porcji" }).click();
  await page.getByRole("button", { name: "Więcej porcji" }).click();
  // 8 porcji zamiast 4: ilości w składnikach i w krokach razy 2, czasy bez zmian
  await expect(page.getByText("400 g mąki pszennej")).toBeVisible();
  await expect(page.getByText("Wymieszaj 400 g mąki z mlekiem.")).toBeVisible();
  await expect(page.getByText("Smaż 2 min z każdej strony.")).toBeVisible();

  await page.getByRole("button", { name: "⏱ 2 min" }).click();
  await page.getByRole("button", { name: "Więcej akcji" }).click();
  for (const name of ["Edytuj", "Zaplanuj", "Do zakupów", "Udostępnij", "Zdjęcie", "Usuń"]) {
    await expect(page.getByRole("dialog").getByRole("button", { name })).toBeVisible();
  }
  await page.getByRole("dialog").getByRole("button", { name: "Zaplanuj" }).click();
  await page.getByRole("button", { name: "Jutro" }).click();
  await expect(page.getByRole("status")).toContainText("Zaplanowano");

  // Minutnik działa dalej na liście przepisów
  await page.getByRole("button", { name: "‹ Wróć" }).click();
  await expect(page.locator(".timers")).toContainText("Naleśniki, krok 2");
});

test("usunięcie przepisu można cofnąć", async ({ page }) => {
  const { id } = await addRecipe("Do usunięcia", ["1 jajko"], ["Ugotuj."]);
  await login(page);
  await page.goto(`/przepis/${id}`);
  await page.getByRole("button", { name: "Więcej akcji" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Usuń" }).click();
  await expect(page.getByRole("status")).toContainText("Usunięto „Do usunięcia”");
  await expect(page.locator(".grid")).not.toContainText("Do usunięcia");
  await page.getByRole("button", { name: "Cofnij" }).click();
  await expect(page.getByRole("heading", { name: "Do usunięcia" })).toBeVisible();
  // Po cofnięciu przepis dalej jest na serwerze
  expect((await server.get(`/api/recipes/${id}`)).ok()).toBeTruthy();
});

test("lista zakupów: działy sklepu, odhaczanie i czyszczenie z „Cofnij”", async ({ page }) => {
  await server.post("/api/shopping/clear", { params: { only_checked: "false" } });
  await login(page);
  await page.getByRole("link", { name: "Zakupy" }).click();
  for (const item of ["mleko", "2 pomidory", "papier do pieczenia"]) {
    await page.getByPlaceholder("Dopisz, np. papier do pieczenia").fill(item);
    await page.getByRole("button", { name: "Dodaj" }).click();
  }
  // Działy przychodzą z serwera po zapisaniu. Przeładowanie dopiero, gdy kolejka zmian jest pusta:
  // przeładowanie w trakcie wysyłania zostawia w kolejce wysłane już „mleko” i dodaje je drugi raz.
  await expect.poll(() => page.evaluate(() => JSON.parse(localStorage.getItem("shopping-queue") ?? "[]").length)).toBe(0);
  await page.reload();
  await expect(page.getByRole("heading", { name: "Warzywa i owoce" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Nabiał i jajka" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Chemia i dom" })).toBeVisible();

  await page.getByText("mleko").click();
  await expect(page.getByRole("heading", { name: "Kupione" })).toBeVisible();
  // Komunikat na dole nad paskiem zakładek - nie zasłania nagłówka strony
  const toast = (await page.getByRole("status").boundingBox())!;
  const tabbar = (await page.locator(".tabbar").boundingBox())!;
  const header = (await page.getByRole("heading", { name: "Zakupy" }).boundingBox())!;
  expect(toast.y + toast.height).toBeLessThanOrEqual(tabbar.y);
  expect(toast.y).toBeGreaterThan(header.y + header.height);
  await page.screenshot({ path: "test-results/zakupy-toast.png" });
  // Kupione też są w działach sklepu, jak lista do kupienia
  await page.getByText("2 pomidory").click();
  await expect(page.locator("h3.aisle-sub")).toHaveCount(2);
  const kupioneNabial = page.locator("section", { has: page.locator("h3.aisle-sub", { hasText: "Nabiał i jajka" }) });
  await expect(kupioneNabial).toContainText("mleko");
  await expect(page.locator("section", { has: page.locator("h3.aisle-sub", { hasText: "Warzywa i owoce" }) })).toContainText("2 pomidory");
  await page.screenshot({ path: "test-results/zakupy-kupione-dzialy.png", fullPage: true });
  // Bez menu „⋯” - „Wyczyść listę” widać od razu na dole listy
  await expect(page.getByRole("button", { name: "Opcje listy" })).toHaveCount(0);
  await page.getByRole("button", { name: "Usuń kupione" }).click();
  await expect(page.getByRole("heading", { name: "Kupione" })).toHaveCount(0);
  await page.getByRole("button", { name: "Cofnij" }).click();
  await expect(page.getByRole("heading", { name: "Kupione" })).toBeVisible();
  await page.getByRole("button", { name: "Wyczyść listę" }).click();
  await expect(page.getByText("Lista jest pusta")).toBeVisible();
  await page.getByRole("button", { name: "Cofnij" }).click();
  await expect(page.getByText("2 pomidory")).toBeVisible();
});

test("lista zakupów: bez powtórzeń, dopisane znowu znika z „Kupione”, w działach alfabetycznie", async ({ page }) => {
  await server.post("/api/shopping/clear", { params: { only_checked: "false" } });
  // Powtórzenie z HA albo przepisu (przez API, z pominięciem podpowiedzi na ekranie)
  for (const text of ["Pomelo żółte", "pomelo żółte", "Ziemniaki", "2 pomidory"]) await server.post("/api/shopping", { data: { text } });
  await login(page);
  await page.getByRole("link", { name: "Zakupy" }).click();
  await expect(page.getByText(/pomelo żółte/i)).toHaveCount(1);
  // W dziale alfabetycznie: pomelo, pomidory, ziemniaki
  const warzywa = page.locator("section", { has: page.getByRole("heading", { name: "Warzywa i owoce" }) });
  await expect(warzywa.locator(".item-text")).toHaveText(["Pomelo żółte", "2 pomidory", "Ziemniaki"]);

  await page.getByText("Pomelo żółte").click();
  await expect(page.locator("h3.aisle-sub")).toHaveCount(1);
  // Ktoś dopisuje pomelo jeszcze raz (np. w HA) - znika z „Kupione”
  await server.post("/api/shopping", { data: { text: "Pomelo żółte" } });
  await page.reload();
  await expect(page.getByText(/pomelo żółte/i)).toHaveCount(1);
  await expect(page.getByRole("heading", { name: "Kupione" })).toHaveCount(0);
});

test("lista zakupów: podpowiedź o gestach tylko do pierwszego użycia gestu", async ({ page }) => {
  await server.post("/api/shopping/clear", { params: { only_checked: "false" } });
  await server.post("/api/shopping", { data: { text: "chleb" } });
  await login(page);
  await page.getByRole("link", { name: "Zakupy" }).click();
  const hint = page.getByText("przesuń w lewo, aby usunąć");
  await expect(hint).toBeVisible();
  // Przytrzymanie wiersza (zmiana tekstu) = gest znany, podpowiedź znika na stałe
  const row = page.locator(".swipe-row", { hasText: "chleb" });
  const box = (await row.boundingBox())!;
  await touchHold(page, { x: box.x + box.width / 2, y: box.y + box.height / 2 });
  await expect(page.getByRole("dialog", { name: "Zmień pozycję" })).toBeVisible();
  await page.reload();
  await expect(page.getByText("chleb")).toBeVisible();
  await expect(hint).toHaveCount(0);
});

test("lista zakupów: podobna pozycja nie dubluje się, a dwie podobne można połączyć", async ({ page }) => {
  await server.post("/api/shopping/clear", { params: { only_checked: "false" } });
  await server.post("/api/shopping", { data: { text: "Pierś z kurczaka" } });
  await server.post("/api/shopping", { data: { text: "Kurczak piersi" } });
  await login(page);
  await page.getByRole("link", { name: "Zakupy" }).click();
  // Dwie podobne już na liście (np. jedna z HA) - podpowiedź „Połącz”
  await expect(page.getByText("to chyba to samo")).toBeVisible();
  await page.screenshot({ path: "test-results/podobne-polacz.png" });
  await page.getByRole("button", { name: "Połącz" }).click();
  await expect(page.getByText("Połączono: zostaje „Pierś z kurczaka”")).toBeVisible();
  await expect(page.getByText("Kurczak piersi")).toHaveCount(0);

  // Dopisanie tego samego produktu inaczej nazwanego nie tworzy duplikatu
  const input = page.getByPlaceholder("Dopisz, np. papier do pieczenia");
  await input.fill("kurczak piersi 1 kg");
  await expect(page.getByText("Już jest na liście:")).toBeVisible();
  await page.screenshot({ path: "test-results/podobne-podpowiedz.png" });
  await page.getByRole("button", { name: "Dodaj", exact: true }).click();
  await expect(page.getByText("Już jest na liście: Pierś z kurczaka")).toBeVisible();
  await expect(page.locator(".checklist .item-text")).toHaveText(["Pierś z kurczaka"]);
});

test("lista zakupów działa bez internetu", async ({ page, context }) => {
  await server.post("/api/shopping/clear", { params: { only_checked: "false" } });
  await login(page);
  await page.getByRole("link", { name: "Zakupy" }).click();
  await expect(page.getByRole("heading", { name: "Zakupy" })).toBeVisible();
  await context.setOffline(true);
  await page.getByPlaceholder("Dopisz, np. papier do pieczenia").fill("masło");
  await page.getByRole("button", { name: "Dodaj" }).click();
  await expect(page.getByText("Brak połączenia")).toBeVisible();
  await expect(page.getByText("masło")).toBeVisible();
  // Po powrocie internetu zmiana trafia na serwer
  await context.setOffline(false);
  await expect(page.getByText("Brak połączenia")).toBeHidden();
  await expect
    .poll(async () => ((await (await server.get("/api/shopping")).json()) as { text: string }[]).map((i) => i.text))
    .toContain("masło");
});

test("lista zakupów: odhaczenie zaraz po usunięciu innej pozycji nie znika", async ({ page, context }) => {
  await openShopping(page, ["chleb", "masło", "ser"]);
  const row = (text: string) => page.locator(".swipe-row", { hasText: text });
  await context.setOffline(true);
  await swipeAway(page, row("chleb"));
  await expect(row("chleb")).toHaveCount(0);
  await row("masło").click();
  await expect(page.getByText("Kupione: masło")).toBeVisible();
  await expect(row("masło")).toHaveClass(/done/);
  await expect(row("chleb")).toHaveCount(0);
  // „Cofnij” dotyczy tylko odhaczenia
  await page.getByRole("button", { name: "Cofnij" }).click();
  await expect(row("masło")).not.toHaveClass(/done/);
  await expect(row("chleb")).toHaveCount(0);
  await row("ser").click();
  await context.setOffline(false);
  await expect.poll(shoppingTexts).toEqual(["masło", "ser"]);
  await expect(row("ser")).toHaveClass(/done/);
});

test("lista zakupów: dopisane zaraz po usunięciu zostaje na liście", async ({ page }) => {
  await page.clock.install();
  await openShopping(page, ["chleb", "masło"]);
  const row = (text: string) => page.locator(".swipe-row", { hasText: text });
  // Usunięte przez pomyłkę i dopisane jeszcze raz
  await swipeAway(page, row("chleb"));
  await expect(row("chleb")).toHaveCount(0);
  await addItem(page, "chleb");
  await page.clock.fastForward(6_000);
  await expect.poll(shoppingTexts).toEqual(["chleb", "masło"]);
  await expect(row("chleb")).toBeVisible();
  // Nowa lista zaczęta zaraz po wyczyszczeniu starej
  await page.getByRole("button", { name: "Wyczyść listę" }).click();
  await expect(page.locator(".swipe-row")).toHaveCount(0);
  await addItem(page, "mleko");
  await page.clock.fastForward(6_000);
  await expect.poll(shoppingTexts).toEqual(["mleko"]);
  await expect(row("mleko")).toBeVisible();
});

test("lista zakupów: usunięta pozycja nie wraca przy odświeżeniu, dopóki można ją cofnąć", async ({ page }) => {
  await openShopping(page, ["chleb", "masło"]);
  const row = (text: string) => page.locator(".swipe-row", { hasText: text });
  await swipeAway(page, row("chleb"));
  await expect(row("chleb")).toHaveCount(0);
  // Powrót internetu odświeża listę z serwera (chleb jeszcze tam jest)
  const fresh = page.waitForResponse((r) => r.url().endsWith("/api/shopping") && r.request().method() === "GET");
  await page.evaluate(() => window.dispatchEvent(new Event("online")));
  await fresh;
  await page.waitForTimeout(200);
  expect(await page.locator(".item-text").allInnerTexts()).toEqual(["masło"]);
  await page.getByRole("button", { name: "Cofnij" }).click();
  await expect(row("chleb")).toBeVisible();
  expect(await shoppingTexts()).toEqual(["chleb", "masło"]);
});

test("lista zakupów: dopisane z innego ekranu zaraz po wyczyszczeniu zostaje na liście", async ({ page }) => {
  await server.put("/api/pantry", { data: { names: ["masło"] } });
  await openShopping(page, ["chleb"]);
  const clear = page.getByRole("button", { name: "Wyczyść listę" });
  const message = page.getByRole("status");
  await clear.click();
  await page.getByRole("link", { name: "Przepisy" }).click();
  await page.locator(".grid .card", { hasText: "Żurek śląski" }).click();
  await page.getByRole("button", { name: "Więcej akcji" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Do zakupów" }).click();
  await expect(message).toContainText("Dodano do listy zakupów (2)");
  await page.waitForTimeout(500);
  expect(await shoppingTexts()).toEqual(["1 l zakwasu", "500 g kiełbasy białej"]);
  // To samo z „W domu”, a przy wolnej sieci stuknięcie od razu widać
  const { late, release } = slowNetwork();
  await page.route("**/api/shopping/clear**", async (route) => {
    await late;
    await route.continue();
  });
  await page.getByRole("link", { name: "Zakupy" }).click();
  await expect(page.locator(".swipe-row")).toHaveCount(2);
  await clear.click();
  await page.getByRole("button", { name: /^W domu/ }).click();
  await page.locator(".swipe-row", { hasText: "masło" }).click();
  await page.getByRole("dialog").getByRole("button", { name: /dopisz do zakupów/ }).click();
  await expect(message).toHaveText("Wysyłam zmiany listy zakupów…");
  release();
  await expect(message).toHaveText("Dopisano do zakupów: masło");
  await page.waitForTimeout(500);
  expect(await shoppingTexts()).toEqual(["masło"]);
});

test("lista zakupów: kupione po „Usuń kupione” zostają, gdy odpowiedź serwera się spóźnia", async ({ page }) => {
  await openShopping(page, ["mleko", "masło", "ser"]);
  const row = (text: string) => page.locator(".swipe-row", { hasText: text });
  await row("mleko").click();
  await expect.poll(async () => ((await (await server.get("/api/shopping")).json()) as { checked: boolean }[]).filter((i) => i.checked).length).toBe(1);
  // Pytanie o listę idzie przed zmianami, a serwer odpowiada już po nich (tak działa synchronizacja z HA)
  const { late, release } = slowNetwork();
  let held = false;
  await page.route("**/api/shopping", async (route) => {
    if (route.request().method() === "GET" && !held) {
      held = true;
      await late;
    }
    await route.continue();
  });
  await page.evaluate(() => window.dispatchEvent(new Event("online")));
  await expect.poll(() => held).toBe(true);
  await page.getByRole("button", { name: "Usuń kupione" }).click();
  await row("masło").click();
  await row("ser").click();
  await expect.poll(shoppingTexts).toEqual(["masło", "ser"]);
  await expect(page.locator(".swipe-row.done")).toHaveCount(2);
  await page.waitForTimeout(300);
  const answer = page.waitForResponse((r) => r.url().endsWith("/api/shopping"));
  release();
  await answer;
  await page.waitForTimeout(200);
  await expect(page.locator(".swipe-row.done")).toHaveCount(2);
});

test("lista zakupów: spóźniona odpowiedź serwera nie przywraca niczego po „Wyczyść listę”", async ({ page }) => {
  await page.clock.install();
  await openShopping(page, ["chleb"]);
  // Dopisane głosem w HA - telefon dowiaduje się o tym z odpowiedzi ułożonej przed wyczyszczeniem
  await server.post("/api/shopping", { data: { text: "jajka" } });
  const { late, release } = slowNetwork();
  let ready = false;
  await page.route("**/api/shopping", async (route) => {
    const response = await route.fetch();
    ready = true;
    await late;
    await route.fulfill({ response });
  });
  await page.evaluate(() => window.dispatchEvent(new Event("online")));
  await expect.poll(() => ready).toBe(true);
  await page.getByRole("button", { name: "Wyczyść listę" }).click();
  await page.clock.fastForward(6_000);
  await expect.poll(shoppingTexts).toEqual([]);
  const answer = page.waitForResponse((r) => r.url().endsWith("/api/shopping"));
  release();
  await answer;
  await page.waitForTimeout(200);
  await expect(page.locator(".swipe-row")).toHaveCount(0);
});

test("lista zakupów: dopisane i usunięte bez internetu nie wraca po połączeniu", async ({ page, context }) => {
  await page.clock.install();
  await openShopping(page, []);
  await context.setOffline(true);
  for (const text of ["herbata", "ryż"]) {
    await addItem(page, text);
    // Ten komunikat przesuwa listę w dół
    await expect(page.getByText("Brak połączenia - zmiany zapiszą się, gdy wróci internet.")).toBeVisible();
    await swipeAway(page, page.locator(".swipe-row", { hasText: text }));
    await expect(page.locator(".swipe-row")).toHaveCount(0);
  }
  await page.clock.fastForward(6_000);
  await context.setOffline(false);
  await expect.poll(() => page.evaluate(() => localStorage.getItem("shopping-queue"))).toBe("[]");
  expect(await shoppingTexts()).toEqual([]);
  await expect(page.locator(".swipe-row")).toHaveCount(0);
});

test("lista zakupów: powrót internetu w trakcie nieudanego wysyłania od razu je ponawia", async ({ page }) => {
  await openShopping(page, []);
  const { late, release } = slowNetwork();
  let tries = 0;
  await page.route("**/api/shopping", async (route) => {
    if (route.request().method() !== "POST" || ++tries > 1) return route.continue();
    await late;
    await route.abort();
  });
  await addItem(page, "herbata");
  await expect.poll(() => tries).toBe(1);
  await page.evaluate(() => window.dispatchEvent(new Event("online")));
  release();
  await expect.poll(shoppingTexts).toEqual(["herbata"]);
  await expect(page.locator(".box.warning")).toHaveCount(0);
});

test("„Cofnij”: następny komunikat nie gubi usunięcia, napis jest czytelny", async ({ page }) => {
  await openShopping(page, ["chleb", "masło"]);
  await swipeAway(page, page.locator(".swipe-row", { hasText: "masło" }));
  const undo = page.getByRole("button", { name: "Cofnij" });
  // Kontrast napisu na pastylce (WCAG: co najmniej 4,5:1) i pole pod palec 44 px
  for (const colorScheme of ["light", "dark"] as const) {
    await page.emulateMedia({ colorScheme });
    const ratio = await undo.evaluate((button) => {
      const light = (color: string) => {
        const [r, g, b] = color.match(/[\d.]+/g)!.map((v) => Number(v) / 255).map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
        return 0.2126 * r + 0.7152 * g + 0.0722 * b;
      };
      const [a, b] = [light(getComputedStyle(button).color), light(getComputedStyle(button.closest(".toast")!).backgroundColor)].sort((x, y) => y - x);
      return (a + 0.05) / (b + 0.05);
    });
    expect(ratio, colorScheme).toBeGreaterThanOrEqual(4.5);
  }
  const box = (await undo.boundingBox())!;
  expect(box.width).toBeGreaterThanOrEqual(44);
  expect(box.height).toBeGreaterThanOrEqual(44);
  // Zwykły komunikat w trakcie czekania na „Cofnij”
  await addItem(page, "chleb");
  await expect(page.getByRole("status")).toHaveText("Już jest na liście: chleb");
  await expect.poll(shoppingTexts, { timeout: 8_000 }).toEqual(["chleb"]);
});

test("edycja: Anuluj bez zmian nie pyta, wklejenie kilku linijek dodaje składniki", async ({ page }) => {
  const { id } = await addRecipe("Placki", ["1 jajko"], ["Smaż."]);
  await login(page);
  await page.goto(`/przepis/${id}/edytuj`);
  const first = page.getByPlaceholder("np. 200 g mąki").first();
  await first.focus();
  await page.evaluate(() => {
    const data = new DataTransfer();
    data.setData("text", "2 jajka\n- 200 g mąki\n• 300 ml mleka");
    document.activeElement!.dispatchEvent(new ClipboardEvent("paste", { clipboardData: data, bubbles: true, cancelable: true }));
  });
  await expect(page.getByPlaceholder("np. 200 g mąki")).toHaveCount(3);
  await expect(page.getByPlaceholder("np. 200 g mąki").nth(2)).toHaveValue("300 ml mleka");

  // Są zmiany - Anuluj pyta; odmowa zostawia formularz
  page.once("dialog", (dialog) => dialog.dismiss());
  await page.getByRole("button", { name: "Anuluj" }).click();
  await expect(page.getByRole("heading", { name: "Edycja" })).toBeVisible();
});

test("edycja nie wisi na „Ładowanie…”, gdy serwer nie odpowie", async ({ page }) => {
  const { id } = await addRecipe("Sernik z bananowym brownie", ["2 banany"], ["Upiecz."]);
  await login(page);
  // Pierwsze wejście bez przepisu w pamięci telefonu: błąd sieci -> komunikat i ponowna próba
  let fail = true;
  await page.route(`**/api/recipes/${id}`, (route) => (fail ? route.abort("failed") : route.continue()));
  await page.goto(`/przepis/${id}/edytuj`);
  await expect(page.getByText("Brak połączenia z serwerem")).toBeVisible();
  fail = false;
  await page.getByRole("button", { name: "Spróbuj ponownie" }).click();
  await expect(page.getByRole("textbox", { name: "Nazwa" })).toHaveValue("Sernik z bananowym brownie");

  // Przepis otwarty wcześniej (jest w pamięci telefonu) - edycja otwiera się od razu, nawet bez serwera
  await page.goto(`/przepis/${id}`);
  await expect(page.getByRole("heading", { name: "Sernik z bananowym brownie" })).toBeVisible();
  fail = true;
  await page.goto(`/przepis/${id}/edytuj`);
  await expect(page.getByRole("textbox", { name: "Nazwa" })).toHaveValue("Sernik z bananowym brownie");
});

test("ugotowane z oceną i notatką trafia do dziennika", async ({ page }) => {
  const { id } = await addRecipe("Gulasz", ["500 g wołowiny"], ["Duś 90 min."]);
  await login(page);
  await page.goto(`/przepis/${id}`);
  await page.getByRole("button", { name: "✅ Ugotowane" }).click();
  const sheet = page.getByRole("dialog", { name: "Jak wyszło?" });
  await sheet.locator(".stars button").nth(3).click();
  await sheet.getByPlaceholder("Notatka na następny raz").fill("mniej soli");
  await sheet.getByRole("button", { name: "✅ Zapisz" }).click();
  await expect(page.getByRole("status")).toContainText("Smacznego");
  await page.getByRole("button", { name: /Ugotowane 1×/ }).click();
  await expect(page.getByRole("dialog", { name: "Dziennik gotowania" })).toContainText("mniej soli");
  await expect(page.getByLabel("Ocena 4 na 5").first()).toBeVisible();
});

test("spiżarnia w Zakupach: odhaczone trafia do „W domu”, termin stawia przepis wyżej", async ({ page }) => {
  // Nazwy składników jak od AI (mianownik), żeby pasowały do spiżarni
  const ingredients = [{ text: "4 pomidory", name: "pomidor" }, { text: "1 cebula", name: "cebula" }];
  if (!(await (await server.get("/api/recipes", { params: { q: "Szakszuka" } })).json()).length)
    await server.post("/api/recipes", { data: { title: "Szakszuka", ingredients, steps: [{ text: "Duś." }] } });
  await server.post("/api/shopping/clear", { params: { only_checked: "false" } });
  await server.put("/api/pantry", { data: { names: ["jajka", "pomidor"] } });
  await server.post("/api/shopping", { data: { text: "masło 200 g" } });
  await login(page);
  await page.getByRole("link", { name: "Zakupy" }).click();
  // Odhaczenie na liście = produkt jest w domu
  await page.getByText("masło 200 g").click();
  await expect(page.getByText("Kupione: masło 200 g")).toBeVisible();
  await page.screenshot({ path: "test-results/zakupy.png" });
  await page.getByRole("button", { name: /W domu/ }).click();
  const row = (name: string) => page.locator(".swipe-row", { hasText: name });
  await expect(row("masło")).toBeVisible();

  // Termin zużycia: stuknięcie w produkt
  await row("pomidor").click();
  await page.getByRole("dialog").getByRole("button", { name: "Jutro" }).click();
  await expect(page.getByRole("heading", { name: "⏰ Zużyj najpierw" })).toBeVisible();
  await expect(row("pomidor")).toContainText("jutro");

  // "Inna data": okno zostaje otwarte przy wyborze dnia, termin zapisuje się po zamknięciu kalendarza
  const inTwoDays = new Date(Date.now() + 2 * 86_400_000);
  const day = `${inTwoDays.getFullYear()}-${String(inTwoDays.getMonth() + 1).padStart(2, "0")}-${String(inTwoDays.getDate()).padStart(2, "0")}`;
  await row("pomidor").click();
  const dateInput = page.getByRole("dialog").locator('input[type="date"]');
  await dateInput.focus(); // jak na iPhonie: kalendarz otwarty, pole ma fokus
  await dateInput.fill(day);
  await expect(page.getByRole("dialog")).toBeVisible();
  await expect(dateInput).toHaveValue(day);
  // Zamknięcie kalendarza = pole traci fokus. Nowy Chromium bez okna (CI) nie wysyła zdarzeń
  // fokusu, więc wysyłamy je sami.
  await dateInput.dispatchEvent("focusout");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(row("pomidor")).toContainText("za 2 dni");

  // „Co ugotuję?” szuka w spiżarni i stawia wyżej przepis, który zużyje pomidor
  await page.goto("/co-ugotowac");
  await expect(page.getByText("Zużyj najpierw: pomidor (za 2 dni)")).toBeVisible();
  await expect(page.locator(".grid .card").first()).toContainText("Szakszuka");
  await expect(page.locator(".grid .card").first()).toContainText("zużyje: pomidor");

  // Dopisanie do zakupów zabiera produkt ze spiżarni
  await page.getByRole("link", { name: "Zmień" }).click();
  await row("jajka").click();
  await page.getByRole("dialog").getByRole("button", { name: /dopisz do zakupów/ }).click();
  await expect(row("jajka")).toHaveCount(0);
  await page.getByRole("button", { name: /Do kupienia/ }).click();
  await expect(page.locator(".swipe-row", { hasText: "jajka" })).toBeVisible();
});

test("„Zawsze w domu” w Zakupy → W domu: dodanie, przeniesienie z listy, usunięcie", async ({ page }) => {
  await server.put("/api/pantry", { data: { names: ["ocet"] } });
  await login(page);
  await page.goto("/zakupy?widok=dom");
  const staples = page.locator("section.staples");
  await expect(staples.getByRole("heading", { name: "🧂 Zawsze w domu" })).toBeVisible();
  await expect(staples.getByRole("button", { name: /: sól$/ })).toBeVisible();

  // Kafelek „＋ dodaj”
  await staples.getByRole("button", { name: "＋ dodaj" }).click();
  await page.getByRole("dialog").getByRole("textbox").fill("bazylia suszona");
  await page.getByRole("dialog").getByRole("button", { name: "Zapisz" }).click();
  await expect(staples.getByRole("button", { name: /: bazylia suszona$/ })).toBeVisible();

  // Produkt z listy przenosimy do „Zawsze w domu”
  await page.locator(".swipe-row", { hasText: "ocet" }).click();
  await page.getByRole("dialog").getByRole("button", { name: /Zawsze w domu/ }).click();
  await expect(page.locator(".swipe-row", { hasText: "ocet" })).toHaveCount(0);
  await expect(staples.getByRole("button", { name: /: ocet$/ })).toBeVisible();
  await page.screenshot({ path: "test-results/zawsze-w-domu.png" });

  // ✕ usuwa
  await staples.getByRole("button", { name: /: bazylia suszona$/ }).click();
  await expect(staples.getByRole("button", { name: /: bazylia suszona$/ })).toHaveCount(0);
  await staples.getByRole("button", { name: /: ocet$/ }).click();

  // W Ustawieniach nie ma już osobnej sekcji
  await page.goto("/ustawienia");
  await expect(page.getByRole("heading", { name: "Ustawienia" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Zawsze w domu" })).toHaveCount(0);
});

test("tryb gotowania: składniki przy kroku i ten sam krok po ponownym otwarciu", async ({ page }) => {
  await login(page);
  await page.locator(".grid .card", { hasText: "Żurek śląski" }).click();
  await page.getByRole("link", { name: /Tryb gotowania/ }).click();
  await page.getByRole("button", { name: "Zaczynamy ›" }).click();
  await expect(page.locator(".cooking-step")).toHaveText("Gotuj kiełbasę 20 min.");
  await expect(page.locator(".step-ingredients")).toHaveText("500 g kiełbasy białej");
  await page.getByRole("button", { name: "Dalej ›" }).click();
  // iPhone zamknął aplikację w tle - po otwarciu jesteśmy na tym samym kroku
  await page.reload();
  await expect(page.locator(".cooking-step")).toHaveText("Wlej 1 l zakwasu.");
  await expect(page.getByText("Krok 2 z 2")).toBeVisible();
});

test("otwarty wcześniej przepis działa bez internetu", async ({ page, context }) => {
  await login(page);
  await page.locator(".grid .card", { hasText: "Sałatka grecka" }).click();
  await expect(page.getByText("200 g fety")).toBeVisible();
  await page.getByRole("button", { name: "‹ Wróć" }).click();
  await context.setOffline(true);
  // Lista i przepis z pamięci telefonu
  await page.getByPlaceholder("Szukaj w przepisach…").fill("sałatka");
  await page.locator(".grid .card", { hasText: "Sałatka grecka" }).click();
  await expect(page.getByText("200 g fety")).toBeVisible();
  await context.setOffline(false);
  // Przepisy leżą w IndexedDB, a nie w localStorage (tam Safari daje tylko ok. 5 MB)
  await expect.poll(async () => (await offlineData(page, "offline-recipes")) ?? "").toContain("Sałatka grecka");
  expect(await page.evaluate(() => localStorage.getItem("offline-recipes"))).toBeNull();
});

test("przepisy offline z localStorage przenoszą się do IndexedDB", async ({ page, context }) => {
  await login(page);
  await page.locator(".grid .card", { hasText: "Sałatka grecka" }).click();
  await expect(page.getByText("200 g fety")).toBeVisible();
  // Stan sprzed aktualizacji: przepisy w localStorage, w IndexedDB pusto
  const saved = await offlineData(page, "offline-recipes", true);
  expect(saved).toContain("Sałatka grecka");
  await page.evaluate((value) => localStorage.setItem("offline-recipes", value), saved!);
  await page.reload();
  await expect(page.getByText("200 g fety")).toBeVisible();
  await expect.poll(async () => (await offlineData(page, "offline-recipes")) ?? "").toContain("Sałatka grecka");
  expect(await page.evaluate(() => localStorage.getItem("offline-recipes"))).toBeNull();
  // Przeniesiony przepis działa bez internetu
  await page.getByRole("button", { name: "‹ Wróć" }).click();
  await context.setOffline(true);
  await page.locator(".grid .card", { hasText: "Sałatka grecka" }).click();
  await expect(page.getByText("200 g fety")).toBeVisible();
  await context.setOffline(false);
});

test("plan: porcje przeliczają listę zakupów", async ({ page }) => {
  await server.post("/api/shopping/clear", { params: { only_checked: "false" } });
  const recipe = await addRecipe("Gulasz na plan", ["500 g wołowiny"], ["Duś 90 min."]);
  // Dziś - minione dni tygodnia są zwinięte
  const now = new Date();
  const day = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
  await server.post("/api/plan", { data: { day, recipe_id: recipe.id } });
  await login(page);
  await page.getByRole("button", { name: "Więcej" }).click();
  await page.locator(".sheet-tile", { hasText: "Plan" }).click();
  await page.getByRole("button", { name: "Liczba porcji" }).first().click();
  await page.getByRole("dialog").getByRole("button", { name: "8", exact: true }).click();
  await expect(page.getByRole("button", { name: "Liczba porcji" }).first()).toHaveText("8 por.");
  await page.getByRole("button", { name: /Składniki z tygodnia/ }).click();
  await expect(page.getByText(/Dodano do listy zakupów/)).toBeVisible();
  const items = (await (await server.get("/api/shopping")).json()) as { text: string }[];
  expect(items.map((i) => i.text)).toContain("1000 g wołowiny");
});

test("rząd kategorii zanika po prawej, gdy jest więcej do przewinięcia", async ({ page }) => {
  const names = ["Zupa", "Obiad", "Śniadanie", "Kolacja", "Desery", "Przekąski", "Ciasta", "Sałatki"];
  await page.route("**/api/categories", (route) => route.fulfill({ json: names.map((name) => ({ name, recipe_count: 1 })) }));
  await login(page);
  const bar = page.locator(".category-bar");
  await expect(bar).toHaveClass(/more-right/);
  await expect(bar).toHaveCSS("mask-image", /linear-gradient/);
  await page.screenshot({ path: "test-results/kategorie-zanikanie.png" });
  // Na końcu rzędu nic już nie ma - bez zanikania
  await bar.evaluate((el) => el.scrollTo({ left: el.scrollWidth }));
  await expect(bar).not.toHaveClass(/more-right/);
});

test("plan: tydzień od dziś, minione dni zwinięte, przepis dodaje się z panelu", async ({ page }) => {
  // Czysty plan na ten tydzień: wcześniejsze testy planują na „Jutro”, a w sobotę to ostatnia
  // karta tygodnia, której ten test używa
  const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  const monday = new Date();
  monday.setDate(monday.getDate() - ((monday.getDay() + 6) % 7));
  const sunday = new Date(monday);
  sunday.setDate(monday.getDate() + 6);
  const planned = await server.get("/api/plan", { params: { start: iso(monday), end: iso(sunday) } });
  expect(planned.ok()).toBeTruthy();
  for (const entry of (await planned.json()) as { id: number }[]) {
    expect((await server.delete(`/api/plan/${entry.id}`)).ok()).toBeTruthy();
  }
  await login(page);
  await page.getByRole("button", { name: "Więcej" }).click();
  // Przy otwartym panelu „Więcej” wyróżniona jest tylko ta zakładka
  await expect(page.locator(".tabbar .active")).toHaveCount(1);
  await expect(page.locator(".tabbar .active")).toHaveText(/Więcej/);
  await page.locator(".sheet-tile", { hasText: "Plan" }).click();
  await expect(page.locator(".tabbar .active")).toHaveText(/Więcej/);
  const weekday = (new Date().getDay() + 6) % 7; // 0 = poniedziałek
  // Pierwsza karta to dziś; minione dni w jednym wierszu
  await expect(page.locator(".plan-day")).toHaveCount(7 - weekday);
  await expect(page.locator(".plan-day").first()).toHaveClass(/today/);
  if (weekday > 0) {
    const past = page.getByRole("button", { name: `Wcześniej w tym tygodniu (${weekday})` });
    await past.click();
    await expect(page.locator(".plan-day")).toHaveCount(7);
    await past.click();
    await expect(page.locator(".plan-day")).toHaveCount(7 - weekday);
  }
  // Bez „+ Dodaj” w każdej karcie
  await expect(page.getByRole("button", { name: "+ Dodaj" })).toHaveCount(0);

  // Ostatni dzień tygodnia (karta przy dole): panel z wyszukiwarką, wyniki nad paskiem zakładek
  const last = page.locator(".plan-day").last();
  await last.locator("h2").click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByPlaceholder("Szukaj przepisu…")).toBeFocused();
  await dialog.getByPlaceholder("Szukaj przepisu…").fill("naleśn");
  const result = dialog.getByRole("button", { name: "Naleśniki" });
  await expect(result).toBeVisible();
  const tabbar = (await page.locator(".tabbar").boundingBox())!;
  const box = (await result.boundingBox())!;
  expect(box.y + box.height).toBeLessThanOrEqual(tabbar.y);
  await page.screenshot({ path: "test-results/plan-panel.png" });
  await result.click();
  await expect(dialog).toHaveCount(0);
  await expect(last).toContainText("Naleśniki");

  // „+” w karcie też otwiera panel; usuwanie pozycji działa jak wcześniej
  await last.getByRole("button", { name: /^Dodaj przepis/ }).click();
  await expect(page.getByRole("dialog").getByPlaceholder("Szukaj przepisu…")).toBeVisible();
  await page.locator(".sheet-backdrop").click({ position: { x: 10, y: 10 } });
  await expect(page.getByRole("dialog")).toHaveCount(0);
  // Inne testy mogą dodać przepisy na ten sam dzień (np. w sobotę „jutro” to niedziela), więc usuwamy właśnie naleśniki
  const pancakes = last.locator(".plan-entry", { hasText: "Naleśniki" });
  const count = await pancakes.count();
  await pancakes.first().getByRole("button", { name: "Usuń z planu" }).click();
  await expect(pancakes).toHaveCount(count - 1);
});

// Pierwszy dzień tygodnia oddalonego o `weeks` od bieżącego, np. "2026-12-28"
function mondayIn(weeks: number): string {
  const day = new Date();
  day.setDate(day.getDate() - ((day.getDay() + 6) % 7) + 7 * weeks);
  return `${day.getFullYear()}-${String(day.getMonth() + 1).padStart(2, "0")}-${String(day.getDate()).padStart(2, "0")}`;
}

test("plan: bez internetu widać zapamiętane tygodnie i komunikat", async ({ page, context }) => {
  const recipe = await addRecipe("Leczo z planu", ["2 papryki"], ["Duś 20 min."]);
  await server.post("/api/plan", { data: { day: mondayIn(1), recipe_id: recipe.id } });
  await server.post("/api/plan", { data: { day: mondayIn(2), recipe_id: recipe.id } });
  await login(page);
  // Bieżący i następny tydzień telefon pobiera sam po otwarciu aplikacji
  const savedPlan = async () => (await offlineData(page, "screen-cache:plan-weeks")) ?? "";
  await expect.poll(savedPlan).toContain("Leczo z planu");
  // Zaplanowane przed chwilą z przepisu też, choć Planu nikt nie otwierał
  await page.getByPlaceholder("Szukaj w przepisach…").fill("naleśniki");
  await page.locator(".grid .card", { hasText: "Naleśniki" }).first().click();
  await page.getByRole("button", { name: "Więcej akcji" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Zaplanuj" }).click();
  await page.getByRole("dialog").getByRole("button", { name: /^Dziś/ }).click();
  await expect.poll(savedPlan).toContain("Naleśniki");
  await context.setOffline(true);
  await page.getByRole("button", { name: "⋯ Więcej" }).click();
  await page.locator(".sheet-tile", { hasText: "Plan" }).click();
  const next = page.getByRole("button", { name: "Następny tydzień" });
  const notice = page.locator(".box.warning");
  await expect(notice).toHaveText("Brak połączenia - to plan zapamiętany w telefonie.");
  await expect(page.locator(".plan-day.today")).toContainText("Naleśniki");
  await next.click();
  await expect(page.locator(".plan-day").first()).toContainText("Leczo z planu");
  await expect(notice).toHaveText("Brak połączenia - to plan zapamiętany w telefonie.");
  // Tygodnia, którego telefon nie zna, nie pokazujemy jako pustego bez słowa
  await next.click();
  await expect(notice).toHaveText("Brak połączenia - tego tygodnia nie ma w pamięci telefonu.");
  await context.setOffline(false);
  await expect(notice).toHaveCount(0);
  await expect(page.locator(".plan-day").first()).toContainText("Leczo z planu");
});

test("plan: spóźniona odpowiedź nie podmienia innego tygodnia, strzałki na szerokość palca", async ({ page }) => {
  const recipe = await addRecipe("Risotto z planu", ["200 g ryżu"], ["Gotuj 20 min."]);
  await server.post("/api/plan", { data: { day: mondayIn(4), recipe_id: recipe.id } });
  await login(page);
  await page.goto("/plan");
  const next = page.getByRole("button", { name: "Następny tydzień" });
  for (const arrow of [next, page.getByRole("button", { name: "Poprzedni tydzień" })]) {
    const box = (await arrow.boundingBox())!;
    expect(box.width).toBeGreaterThanOrEqual(44);
    expect(box.height).toBeGreaterThanOrEqual(44);
  }
  // Wolna sieć: tydzień 3 odpowiada dopiero, gdy na ekranie jest już tydzień 4
  const { late, release } = slowNetwork();
  let answered = false;
  await page.route(`**/api/plan?start=${mondayIn(3)}*`, async (route) => {
    const response = await route.fetch();
    await late;
    await route.fulfill({ response });
    answered = true;
  });
  for (let i = 0; i < 4; i++) await next.click();
  await expect(page.locator(".plan-day").first()).toContainText("Risotto z planu");
  release();
  await expect.poll(() => answered).toBe(true);
  await page.waitForTimeout(300);
  await expect(page.locator(".plan-day").first()).toContainText("Risotto z planu");
});

test("promocje: lista ze sklepami, dodanie do zakupów i przepisy z promocji", async ({ page }) => {
  // Gazetki są w internecie i czyta je AI - tutaj podstawiamy gotowe odpowiedzi serwera
  const promo = (id: number, store: string, name: string, ingredient: string, price: string, category = "jedzenie") => ({
    id, store, name, category, ingredient, price, note: "", leaflet: "Gazetka", valid_from: null, valid_to: null,
    discount: id === 1 ? 30 : 0,
    aisle: category === "czystosc" ? "Chemia i dom" : id === 1 ? "Nabiał i jajka" : "Sypkie i makarony",
    aisle_order: category === "czystosc" ? 11 : id === 1 ? 4 : 7,
    image_url: "",
    key: ingredient || name.toLowerCase(),
    favorite: false,
  });
  const promos = [
    promo(1, "Biedronka", "Mleko UHT 3,2%", "mleko", "1,99 zł"),
    promo(2, "Lidl", "Mąka pszenna typ 450", "mąka pszenna", "1,79 zł"),
    promo(3, "Lidl", "Płyn do naczyń Ludwik", "", "4,99 zł", "czystosc"),
  ];
  await page.route("**/api/promotions", (route) => route.fulfill({ json: promos }));
  await page.route("**/api/promotions/favorites", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/promotions/status", (route) =>
    route.fulfill({ json: { stores: ["Lidl", "Biedronka"], running: false, progress: "", last_check: null, errors: [], leaflets: [] } }),
  );
  let added = false;
  await page.route("**/api/promotions/1/shopping", (route) => {
    added = true;
    return route.fulfill({ status: 201, json: { id: 999, text: "Mleko UHT 3,2% (Biedronka 1,99 zł)", recipes: "", checked: false, aisle: "Inne", aisle_order: 99, in_ha: false, promo: "Biedronka 1,99 zł" } });
  });

  await login(page);
  await page.getByRole("button", { name: "Więcej" }).click();
  await page.getByRole("link", { name: "Promocje" }).click();
  await expect(page.getByRole("heading", { name: "Biedronka" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Lidl" })).toBeVisible();
  // Działy sklepu i rabat w %
  await expect(page.getByRole("heading", { name: "Nabiał i jajka" })).toBeVisible();
  await expect(page.locator(".promo-discount")).toHaveText("-30%");

  // Szukanie i chowanie sklepu
  await page.getByPlaceholder("Szukaj, np. masło, kurczak…").fill("maka");
  await expect(page.locator(".promo-row")).toHaveCount(1);
  await page.getByRole("button", { name: "Wyczyść wyszukiwanie" }).click();
  await expect(page.getByPlaceholder("Szukaj, np. masło, kurczak…")).toHaveValue("");
  // Chowanie środków czystości, potem całego Lidla
  await page.locator(".chips").getByRole("button", { name: "🧽 Czystość" }).click();
  await expect(page.locator(".promo-row")).toHaveCount(2);
  await page.locator(".chips").getByRole("button", { name: "Lidl" }).click();
  await expect(page.locator(".promo-row")).toHaveCount(1);
  // Filtry zostają po ponownym wejściu
  await page.reload();
  await expect(page.locator(".promo-row")).toHaveCount(1);

  await page.locator(".promo-row").first().click();
  await page.getByRole("button", { name: "🛒 Dodaj do listy zakupów" }).click();
  await expect(page.getByText("Dodano do zakupów: Mleko UHT 3,2%")).toBeVisible();
  expect(added).toBeTruthy();

  // Przepisy z promocji (prawdziwe dopasowanie na serwerze nie widzi podstawionych promocji - też podstawiamy)
  const naleśniki = await addRecipe("Naleśniki", [], []);
  await page.route("**/api/promotions/recipes", async (route) => {
    const recipe = await (await server.get(`/api/recipes/${naleśniki.id}`)).json();
    return route.fulfill({ json: [{ recipe, promos: [{ ingredient: "mleko", store: "Biedronka", label: "Biedronka 1,99 zł" }] }] });
  });
  await page.getByRole("link", { name: "Co ugotuję?" }).click();
  await expect(page.getByRole("heading", { name: "🏷️ Z promocji" })).toBeVisible();
  await expect(page.getByText("🏷️ 1 w promocji: mleko")).toBeVisible();
  // Wybór sklepu w sekcji: bez Biedronki przepis znika
  const promoBox = page.locator("section.box", { has: page.getByRole("heading", { name: "🏷️ Z promocji" }) });
  await promoBox.getByRole("button", { name: "Biedronka" }).click();
  await expect(page.getByText("🏷️ 1 w promocji: mleko")).toHaveCount(0);
  await promoBox.getByRole("button", { name: "Biedronka" }).click();

  // Plakietka przy składniku w przepisie
  await page.getByText("🏷️ 1 w promocji: mleko").click();
  await expect(page.getByRole("heading", { name: "Naleśniki" })).toBeVisible();
});

test("promocje: opis akcji zamiast ceny idzie pod nazwę, panel zamyka się przeciągnięciem w dół", async ({ page }) => {
  const long = {
    id: 7, store: "Biedronka", name: "Wszystkie kawy Nescafé i Dolce Gusto z kartą lub aplikacją", category: "jedzenie",
    ingredient: "kawa", price: "drugi tańszy produkt 80% taniej", note: "", leaflet: "Gazetka", valid_from: null, valid_to: "2026-11-21",
    discount: 80, aisle: "Napoje", aisle_order: 9, image_url: "", key: "kawa", favorite: false,
  };
  await page.route("**/api/promotions", (route) => route.fulfill({ json: [long] }));
  await page.route("**/api/promotions/favorites", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/promotions/status", (route) =>
    route.fulfill({ json: { stores: ["Biedronka"], running: false, progress: "", last_check: null, errors: [], leaflets: [] } }),
  );
  await login(page);
  await page.goto("/promocje");
  const row = page.locator(".promo-row").first();
  await expect(row.locator(".promo-deal")).toHaveText("drugi tańszy produkt 80% taniej");
  await expect(row.locator(".promo-price strong")).toHaveCount(0);
  await expect(row.locator(".promo-discount")).toHaveText("-80%");
  // Nazwa ma większość szerokości wiersza, a nie jedno słowo w linii
  const name = await row.locator(".grow").boundingBox();
  const all = await row.boundingBox();
  expect(name!.width).toBeGreaterThan(all!.width * 0.55);
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/promocje-dlugi-opis.png` });

  // Panel promocji: przeciągnięcie w dół zamyka
  await row.click();
  const sheet = page.locator(".sheet");
  await expect(sheet).toBeVisible();
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/promocje-panel.png` });
  await sheet.evaluate((el) => {
    const box = el.getBoundingClientRect();
    const x = box.left + box.width / 2;
    const touch = (y: number) => new Touch({ identifier: 1, target: el, clientX: x, clientY: y });
    const fire = (type: string, y: number) =>
      el.dispatchEvent(new TouchEvent(type, { bubbles: true, cancelable: true, touches: type === "touchend" ? [] : [touch(y)], changedTouches: [touch(y)] }));
    const y0 = box.top + 20;
    fire("touchstart", y0);
    for (let dy = 10; dy <= 150; dy += 20) fire("touchmove", y0 + dy);
    fire("touchend", y0 + 150);
  });
  await expect(sheet).toHaveCount(0);
});

test("import: zawieszony import da się anulować", async ({ page }) => {
  let jobs = [{ id: 1, kind: "url", source: "https://aniagotuje.pl/przepis/ciapkapusta", status: "running", error: "", recipe_id: null, recipe_count: 0, created_at: "2026-11-10T08:00:00" }];
  await page.route("**/api/imports", (route) => route.fulfill({ json: jobs }));
  await page.route("**/api/imports/1", (route) => {
    expect(route.request().method()).toBe("DELETE");
    jobs = [];
    return route.fulfill({ status: 204 });
  });
  await login(page);
  await page.goto("/dodaj");
  await expect(page.getByText("⏳ czytam przepis…")).toBeVisible();
  await page.getByRole("button", { name: "anuluj" }).click();
  await expect(page.getByText("aniagotuje.pl/przepis/ciapkapusta")).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Ostatnie importy" })).toHaveCount(0);
});

test("import: gotowy wpis usuwa się z historii, a „usuń przepis” kasuje też przepis (z Cofnij)", async ({ page }) => {
  let jobs = [
    { id: 2, kind: "url", source: "https://example.pl/bigos", status: "done", error: "", recipe_id: 77, recipe_count: 1, created_at: "2026-11-10T08:00:00", recipe_title: "Bigos", recipe_thumb: "" },
    { id: 3, kind: "url", source: "https://example.pl/zurek", status: "done", error: "", recipe_id: 78, recipe_count: 1, created_at: "2026-11-10T08:00:00", recipe_title: "Żurek", recipe_thumb: "" },
  ];
  const deleted: string[] = [];
  await page.route("**/api/imports", (route) => route.fulfill({ json: jobs }));
  await page.route(/\/api\/(imports|recipes)\/(2|3|77|78)$/, (route) => {
    if (route.request().method() !== "DELETE") return route.fallback();
    deleted.push(new URL(route.request().url()).pathname);
    jobs = jobs.filter((j) => !route.request().url().endsWith(`/imports/${j.id}`));
    return route.fulfill({ status: 204 });
  });
  await login(page);
  await page.goto("/dodaj");
  // Zwarty wiersz: nazwa przepisu zamiast linku, akcje pod „⋯”
  const bigos = page.locator(".jobs li", { hasText: "Bigos" });
  await expect(page.getByText("example.pl/bigos")).toHaveCount(0);
  const rowBox = (await bigos.boundingBox())!;
  expect(rowBox.height).toBeLessThan(70);
  await bigos.getByRole("button", { name: "Opcje importu" }).click();
  // W panelu widać wprowadzony adres, można go skopiować albo otworzyć
  const sheet = page.getByRole("dialog");
  await expect(sheet.getByText("https://example.pl/bigos")).toBeVisible();
  await expect(sheet.getByRole("button", { name: "Kopiuj adres" })).toBeVisible();
  await expect(sheet.getByRole("button", { name: "Otwórz link" })).toBeVisible();
  await sheet.getByRole("button", { name: "Usuń z listy" }).click();
  await expect(bigos).toHaveCount(0);
  expect(deleted).toEqual(["/api/imports/2"]);
  const zurek = page.locator(".jobs li", { hasText: "Żurek" });
  await zurek.getByRole("button", { name: "Opcje importu" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Usuń przepis" }).click();
  await expect(zurek).toHaveCount(0);
  await expect(page.getByText("Usunięto przepis")).toBeVisible();
  // Po kilku sekundach (czas na "Cofnij") serwer usuwa przepis i wpis
  await expect.poll(() => deleted, { timeout: 10000 }).toEqual(["/api/imports/2", "/api/recipes/78", "/api/imports/3"]);
});

test("lista przepisów: wybór widoku (lista, kafelki) zostaje zapamiętany", async ({ page }) => {
  await login(page);
  await expect(page.locator(".grid.view-medium")).toBeVisible();
  // Przyciski w nagłówku mają podpisy, nie same ikony
  await expect(page.locator(".topbar .head-chip").filter({ hasText: "Widok" })).toBeVisible();
  await expect(page.locator(".topbar .head-chip").filter({ hasText: "Losuj" })).toBeVisible();
  await page.getByRole("button", { name: "Widok przepisów: Średnie kafelki" }).click();
  await expect(page.getByRole("dialog").getByRole("button", { name: /^Średnie kafelki/ })).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByText("3 w rzędzie")).toBeVisible();
  await page.getByRole("dialog").getByRole("button", { name: /^Lista/ }).click();
  await expect(page.locator(".grid.view-list")).toBeVisible();
  await page.reload();
  await expect(page.locator(".grid.view-list")).toBeVisible();
  await page.getByRole("button", { name: "Widok przepisów: Lista" }).click();
  await page.getByRole("dialog").getByRole("button", { name: /^Średnie kafelki/ }).click();
  await expect(page.locator(".grid.view-medium")).toBeVisible();
});

test("ceny z promocji przy składnikach można wyłączyć w Ustawieniach", async ({ page }) => {
  const promo = (id: number, name: string, ingredient: string, price: string) => ({
    id, store: "Biedronka", name, category: "jedzenie", ingredient, price, note: "", leaflet: "Gazetka",
    valid_from: null, valid_to: null, discount: 0, aisle: "Mięso", aisle_order: 1, image_url: "", key: ingredient, favorite: false,
  });
  // AI przypisało schabowi także "sól" - przy soli ceny schabu nie pokazujemy
  await page.route("**/api/promotions", (route) =>
    route.fulfill({ json: [promo(1, "Schab wieprzowy bez kości", "schab", "14,99 zł/kg"), promo(2, "Schab wieprzowy bez kości", "sól", "14,99 zł/kg")] }),
  );
  const response = await server.post("/api/recipes", {
    data: {
      title: "Kotlety schabowe", servings: "4 porcje", steps: [{ text: "Usmaż." }],
      ingredients: [{ text: "4 kotlety ze schabu", name: "schab" }, { text: "1/2 łyżeczki soli", name: "sól" }],
    },
  });
  const { id } = (await response.json()) as { id: number };

  await login(page);
  await page.goto(`/przepis/${id}`);
  await expect(page.locator(".checklist .tag-promo")).toHaveCount(1);
  await expect(page.locator(".checklist li", { hasText: "schabu" }).locator(".tag-promo")).toHaveText("🏷️ Biedronka 14,99 zł/kg");

  await page.goto("/ustawienia/zakupy");
  const toggle = page.getByRole("switch", { name: "Pokazuj ceny z promocji przy składnikach" });
  await expect(toggle).toBeChecked();
  await toggle.click();
  await expect(toggle).not.toBeChecked();

  await page.goto(`/przepis/${id}`);
  await expect(page.getByRole("heading", { name: "Kotlety schabowe" })).toBeVisible();
  await expect(page.locator(".tag-promo")).toHaveCount(0);
  // Wybór zostaje zapamiętany
  await page.reload();
  await expect(page.getByRole("heading", { name: "Kotlety schabowe" })).toBeVisible();
  await expect(page.locator(".tag-promo")).toHaveCount(0);
});

test("zakupy: promocje z każdego sklepu, bez sklepów odznaczonych w Promocjach", async ({ page }) => {
  const hit = (store: string, label: string) => ({ ingredient: "masło", store, label });
  await page.route("**/api/shopping", (route) =>
    route.fulfill({
      json: [
        {
          id: 1, text: "masło", recipes: "", checked: false, aisle: "Nabiał i jajka", aisle_order: 4, in_ha: false,
          promo: "Biedronka 2,49 zł", promos: [hit("Biedronka", "Biedronka 2,49 zł"), hit("Kaufland", "Kaufland 4,99 zł"), hit("Lidl", "Lidl 5,99 zł")],
        },
      ],
    }),
  );
  await login(page);
  await page.goto("/zakupy");
  const badges = page.locator(".item-text", { hasText: "masło" }).locator("..").locator(".tag-promo");
  await expect(badges).toHaveText(["🏷️ Biedronka 2,49 zł", "🏷️ Kaufland 4,99 zł", "🏷️ Lidl 5,99 zł"]);
  // Biedronka i Lidl odznaczone w Promocjach (zapamiętane w telefonie)
  await page.evaluate(() => localStorage.setItem("promo-hidden-stores", JSON.stringify(["Biedronka", "Lidl"])));
  await page.reload();
  await expect(badges).toHaveText(["🏷️ Kaufland 4,99 zł"]);
});

test("konta: właściciel dodaje domownika, a ten widzi przepisy, ale zmienia tylko swoje", async ({ page }) => {
  await login(page);
  await page.goto("/ustawienia");
  await page.getByRole("link", { name: /^Konto i domownicy/ }).click();
  await page.getByPlaceholder("Nazwa nowego konta, np. imię").fill("Naszman");
  await page.getByPlaceholder("Hasło (min. 4 znaki)").fill("brat123");
  await page.getByRole("button", { name: "Dodaj konto" }).click();
  await expect(page.locator(".account-list")).toContainText("Naszman");
  await page.screenshot({ path: "test-results/konta-wlasciciel.png" });
  // Wylogowanie jest na głównym ekranie Ustawień
  await page.getByRole("button", { name: "‹ Wróć" }).click();
  await page.getByRole("button", { name: /^Wyloguj/ }).click();

  await page.getByPlaceholder("Nazwa konta").fill("Naszman");
  await page.getByPlaceholder("Hasło").fill("brat123");
  await page.getByRole("button", { name: "Zaloguj" }).click();
  await expect(page.getByRole("button", { name: "Wyloguj (Naszman)" })).toBeVisible();
  await page.goto("/");
  await expect(page.getByText("Naleśniki")).toBeVisible();
  await page.getByText("Naleśniki").click();
  await page.getByRole("button", { name: "Więcej akcji" }).click();
  await expect(page.getByRole("button", { name: "Zaplanuj" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Edytuj" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Usuń" })).toHaveCount(0);

  await page.goto("/ustawienia");
  await expect(page.getByRole("link", { name: /^Twoje konto/ })).toBeVisible();
  await expect(page.getByRole("link", { name: /Kopia zapasowa/ })).toHaveCount(0);
  await expect(page.getByRole("link", { name: /Porządki/ })).toHaveCount(0);
  // Podstrony właściciela wracają na listę
  await page.goto("/ustawienia/kopia");
  await expect(page).toHaveURL(/\/ustawienia$/);
  await page.getByRole("link", { name: /^Twoje konto/ }).click();
  await expect(page.getByRole("heading", { name: "Twoje konto" })).toBeVisible();
  await expect(page.getByPlaceholder("Obecne hasło")).toBeVisible();
  await page.screenshot({ path: "test-results/konta-domownik.png" });
  await page.getByRole("button", { name: "‹ Wróć" }).click();
  await page.getByRole("button", { name: /^Wyloguj/ }).click();
  await expect(page.getByRole("button", { name: "Zaloguj" })).toBeVisible();
});

test("po wygaśnięciu sesji inna osoba na tym telefonie nie widzi cudzych danych", async ({ page, context }) => {
  const konto = await server.post("/api/auth/accounts", { data: { name: "Zosia", password: "zosia123" } });
  expect([200, 201, 400, 409]).toContain(konto.status()); // 400/409 = konto już jest (ponowiony test)
  await login(page);
  // Dane właściciela zapamiętane w telefonie i ustawienie samego telefonu
  await page.evaluate(() => {
    localStorage.setItem("chat-messages", JSON.stringify([{ role: "user", text: "tajny przepis" }]));
    localStorage.setItem("screen-cache:plan", "{}");
    localStorage.setItem("ui-scale", "110");
  });
  // Sesja wygasła (bez wylogowania) i loguje się domownik
  await context.clearCookies();
  await page.reload();
  await page.getByPlaceholder("Nazwa konta").fill("Zosia");
  await page.getByPlaceholder("Hasło").fill("zosia123");
  await page.getByRole("button", { name: "Zaloguj" }).click();
  await expect(page.getByRole("heading", { name: "Przepisy" })).toBeVisible();
  await expect.poll(() => page.evaluate(() => localStorage.getItem("personal-owner"))).toMatch(/^user:\d+$/);
  expect(await page.evaluate(() => localStorage.getItem("chat-messages"))).toBeNull();
  expect(await page.evaluate(() => localStorage.getItem("screen-cache:plan"))).toBeNull();
  // Zapamiętane ekrany leżą w IndexedDB - tam też nic nie zostaje
  await expect.poll(() => offlineData(page, "screen-cache:plan")).toBeNull();
  expect(await page.evaluate(() => localStorage.getItem("ui-scale"))).toBe("110");
  // Zwykłe wylogowanie: dane Zosi znikają, a aplikacja wraca do logowania od zera
  await page.evaluate(() => localStorage.setItem("chat-messages", "[]"));
  await page.goto("/ustawienia");
  await page.getByRole("button", { name: /^Wyloguj/ }).click();
  await expect(page.getByRole("button", { name: "Zaloguj" })).toBeVisible();
  expect(await page.evaluate(() => localStorage.getItem("chat-messages"))).toBeNull();
  expect(await page.evaluate(() => localStorage.getItem("personal-owner"))).toBeNull();
});

test("wylogowanie zaraz po wyczyszczeniu listy zakupów nie rusza listy następnej osoby", async ({ page, baseURL }) => {
  const konto = await server.post("/api/auth/accounts", { data: { name: "Zosia", password: "zosia123" } });
  expect([200, 201, 400, 409]).toContain(konto.status()); // 400/409 = konto już jest
  const zosia = await request.newContext({ baseURL });
  expect((await zosia.post("/api/auth/login", { data: { name: "Zosia", password: "zosia123" } })).ok()).toBeTruthy();
  await zosia.post("/api/shopping/clear", { params: { only_checked: "false" } });
  await zosia.post("/api/shopping", { data: { text: "kefir" } });
  await openShopping(page, ["chleb"]);
  await page.getByRole("button", { name: "Wyczyść listę" }).click();
  // Od razu, zanim zniknie „Cofnij”
  await page.getByRole("button", { name: "Więcej" }).click();
  await page.locator(".sheet-tile", { hasText: "Ustawienia" }).click();
  await page.getByRole("button", { name: /^Wyloguj/ }).click();
  await page.getByPlaceholder("Nazwa konta").fill("Zosia");
  await page.getByPlaceholder("Hasło").fill("zosia123");
  await page.getByRole("button", { name: "Zaloguj" }).click();
  await page.getByRole("link", { name: "🛒 Zakupy" }).click();
  await expect(page.locator(".item-text")).toHaveText(["kefir"]);
  await page.waitForTimeout(500);
  expect(((await (await zosia.get("/api/shopping")).json()) as { text: string }[]).map((i) => i.text)).toEqual(["kefir"]);
  expect(await shoppingTexts()).toEqual([]);
  await zosia.dispose();
});

test("wylogowanie bez internetu mówi, że się nie udało", async ({ page, context }) => {
  await login(page);
  await page.getByRole("button", { name: "⋯ Więcej" }).click();
  await page.locator(".sheet-tile", { hasText: "Ustawienia" }).click();
  const logout = page.getByRole("button", { name: /^Wyloguj/ });
  await expect(logout).toBeVisible();
  await context.setOffline(true);
  await logout.click();
  await expect(page.getByRole("status")).toHaveText("Brak połączenia z serwerem - spróbuj jeszcze raz.");
  await context.setOffline(false);
  await logout.click();
  await expect(page.getByRole("button", { name: "Zaloguj" })).toBeVisible();
});

test("ustawienia: numer wersji aplikacji na samym dole", async ({ page }) => {
  const version = /^version:\s*"([^"]+)"/m.exec(readFileSync(new URL("../../ha-addon/config.yaml", import.meta.url), "utf-8"))?.[1];
  expect(version).toBeTruthy();
  await login(page);
  await page.goto("/ustawienia");
  const label = page.locator(".settings-version");
  await expect(label).toHaveText(`Smocza strawa ${version}`);
  // Na samym dole: pod przyciskiem wylogowania
  const logout = await page.getByRole("button", { name: /^Wyloguj/ }).boundingBox();
  const box = await label.boundingBox();
  expect(box!.y).toBeGreaterThan(logout!.y);
});

test("ustawienia: krótka lista grup, wejście do podstrony i powrót", async ({ page }) => {
  await login(page);
  await page.getByRole("button", { name: "Więcej" }).click();
  await page.getByRole("link", { name: "Ustawienia" }).click();
  await expect(page.getByRole("heading", { name: "Ustawienia" })).toBeVisible();
  // Na głównym ekranie tylko lista grup ze stanem - bez suwaków i przycisków sekcji
  const rows = page.locator(".settings-row");
  await expect(rows).toHaveText([/Konto i domownicy/, /Wygląd.*Motyw: Klasyczny/, /Zakupy i promocje.*Ceny z gazetek: wł\./, /Kopia zapasowa/, /Porządki/, /Informacje/]);
  await expect(page.getByRole("button", { name: "Przywróć domyślne" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: /^Wyloguj/ })).toBeVisible();
  for (const row of await rows.all()) {
    const box = (await row.boundingBox())!;
    expect(box.x + box.width).toBeLessThanOrEqual(page.viewportSize()!.width);
  }

  await page.getByRole("link", { name: /^Wygląd/ }).click();
  await expect(page).toHaveURL(/\/ustawienia\/wyglad$/);
  await expect(page.getByRole("heading", { name: "Wygląd", level: 1 })).toBeVisible();
  await expect(page.getByRole("radiogroup", { name: "Motyw" })).toBeVisible();
  await expect(page.getByRole("button", { name: /^Wyloguj/ })).toHaveCount(0);
  // Zakładka "Więcej" dalej podświetlona na podstronie
  await expect(page.locator(".tabbar button.active")).toHaveText(/Więcej/);
  await page.getByRole("button", { name: "‹ Wróć" }).click();
  await expect(page).toHaveURL(/\/ustawienia$/);
  await expect(page.getByRole("heading", { name: "Ustawienia" })).toBeVisible();

  // Kopia zapasowa jako osobna podstrona; otwarta z linku wraca na listę Ustawień
  await page.goto("/ustawienia/kopia");
  await expect(page.getByRole("heading", { name: "Kopia zapasowa", level: 1 })).toBeVisible();
  await expect(page.getByRole("link", { name: "Pobierz kopię" })).toBeVisible();
  await page.getByRole("button", { name: "‹ Wróć" }).click();
  await expect(page).toHaveURL(/\/ustawienia$/);
  // Nieznana grupa - lista Ustawień
  await page.goto("/ustawienia/cos-innego");
  await expect(page).toHaveURL(/\/ustawienia$/);
});

test("wygląd: skala grup co 5% w Ustawieniach, zapamiętana w telefonie", async ({ page }) => {
  await login(page);
  await page.goto("/ustawienia/wyglad");
  const smaller = page.getByRole("button", { name: "Tytuły: mniejsze" });
  await smaller.click();
  await smaller.click();
  await expect(page.getByLabel("Tytuły: wielkość")).toHaveText("80%");
  await expect(page.getByText("Ustawione teraz:")).toContainText("Tytuły 80%");
  // h1 ma 1.5rem = 24 px; domyślnie 90%, po dwóch „mniejsze” 80%
  const h1Size = () => page.locator("h1").first().evaluate((e) => getComputedStyle(e).fontSize);
  expect(await h1Size()).toBe("19.2px");
  // Odstępy i kółka też osobno
  await page.getByRole("button", { name: "Kółka do odhaczania: większe" }).click();
  await expect(page.getByLabel("Kółka do odhaczania: wielkość")).toHaveText("100%");

  await page.reload();
  await expect(page.getByLabel("Tytuły: wielkość")).toHaveText("80%");
  expect(await h1Size()).toBe("19.2px");

  await page.getByRole("button", { name: "Przywróć domyślne" }).click();
  await expect(page.getByText("Ustawione teraz:")).toContainText("wszystko domyślne");
  expect(await h1Size()).toBe("21.6px");
});

test("pola do pisania mają co najmniej 16 px także przy mniejszym tekście (iPhone nie przybliża ekranu)", async ({ page }) => {
  await login(page);
  // Przybliżanie po stuknięciu w pole blokuje też maximum-scale=1
  await expect(page.locator('meta[name="viewport"]')).toHaveAttribute("content", /maximum-scale=1/);
  await page.goto("/ustawienia/wyglad");
  const smaller = page.getByRole("button", { name: "Tekst: mniejsze" });
  for (let i = 0; i < 4; i++) await smaller.click();
  await expect(page.getByLabel("Tekst: wielkość")).toHaveText("65%");
  const smallestField = () =>
    page.evaluate(() =>
      Math.min(...[...document.querySelectorAll("input, textarea, select")].map((e) => parseFloat(getComputedStyle(e).fontSize))),
    );
  for (const path of ["/ustawienia/konto", "/", "/dodaj", "/zakupy"]) {
    await page.goto(path);
    await page.locator("input, textarea, select").first().waitFor({ state: "attached" });
    expect(await smallestField(), path).toBeGreaterThanOrEqual(16);
  }
  // Zwykły tekst dalej się zmniejsza
  expect(await page.locator("body").evaluate((e) => parseFloat(getComputedStyle(e).fontSize))).toBeLessThan(16);
  await page.goto("/ustawienia/wyglad");
  await page.getByRole("button", { name: "Przywróć domyślne" }).click();
});

test("wygląd: podgląd przepisu, stuknięty element zmienia się od razu", async ({ page }) => {
  await login(page);
  await page.goto("/ustawienia/wyglad");
  const preview = page.getByLabel("Podgląd wyglądu");
  await preview.scrollIntoViewIfNeeded();
  const title = preview.getByRole("heading", { name: "Placki ziemniaczane" });
  const size = () => title.evaluate((e) => getComputedStyle(e).fontSize);
  expect(await size()).toBe("21.6px");
  // Stuknięcie tytułu w podglądzie wybiera grupę "Tytuły" i pokazuje jej przyciski pod podglądem
  await title.click();
  await expect(page.locator(".scale-preview-bar")).toContainText("Tytuły");
  await page.getByRole("button", { name: "Podgląd: większe" }).click();
  await expect(page.getByLabel("Podgląd: wielkość")).toHaveText("95%");
  await expect(page.getByLabel("Tytuły: wielkość")).toHaveText("95%");
  expect(await size()).toBe("22.8px");
  await page.screenshot({ path: "test-results/wyglad-podglad.png" });
  // Minutnik w podglądzie to osobna grupa
  await preview.locator(".timer-time").click();
  await expect(page.locator(".scale-preview-bar")).toContainText("Minutnik");
  await page.getByRole("button", { name: "Przywróć domyślne" }).click();
  expect(await size()).toBe("21.6px");
});

test("zdjęcie przepisu: gdy żadne nie pasuje, pokazuje inne albo bierze własne", async ({ page }) => {
  const recipe = await addRecipe("Sernik bez zdjęcia", ["1 kg twarogu"], ["Upiecz."]);
  const svg = (label: string) => `data:image/svg+xml,${encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" width="40" height="30"><text y="20">${label}</text></svg>`)}`;
  const first = ["a", "b", "c", "d"].map(svg);
  const second = ["e", "f"].map(svg);
  let asked: { skip: string[]; round: number } | null = null;
  await page.route(`**/api/recipes/${recipe.id}/image-candidates`, (route) => {
    if (route.request().method() === "GET") return route.fulfill({ json: first });
    asked = route.request().postDataJSON();
    return route.fulfill({ json: asked!.round === 1 ? second : [] });
  });
  await login(page);
  await page.goto(`/przepis/${recipe.id}`);
  await page.getByRole("button", { name: "🔍 Znajdź zdjęcie w internecie" }).click();
  await expect(page.locator(".candidates img")).toHaveCount(4);

  // Kolejna partia - bez zdjęć, które już były
  await page.getByRole("button", { name: "🔄 Pokaż inne" }).click();
  await expect(page.locator(".candidates img")).toHaveCount(2);
  expect(asked).toEqual({ skip: first, round: 1 });
  // Gdy nic więcej nie ma, zostają ostatnie propozycje i podpowiedź
  await page.getByRole("button", { name: "🔄 Pokaż inne" }).click();
  await expect(page.getByText("Nie znalazłem już innych zdjęć")).toBeVisible();
  await expect(page.locator(".candidates img")).toHaveCount(2);

  // Własne zdjęcie z telefonu
  const png = Buffer.from(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==",
    "base64",
  );
  await page.locator(".image-candidates input[type=file]").setInputFiles({ name: "sernik.png", mimeType: "image/png", buffer: png });
  await expect(page.locator("img.hero")).toBeVisible();
  await expect(page.locator(".image-candidates")).toHaveCount(0);
});

test("aktualizacja dodatku: ekran „Trwa aktualizacja” zamiast czarnego, potem aplikacja wraca sama", async ({ page }) => {
  await login(page);
  // Tailscale/HA odpowiada 502 bez treści, gdy dodatek się aktualizuje
  await page.route("**/api/**", (route) => route.fulfill({ status: 502, body: "" }));
  await page.reload();
  await expect(page.getByRole("heading", { name: "Smok warzy nową miksturę" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Pracuj bez połączenia" })).toBeVisible();

  // Serwer wraca - aplikacja sama się przeładowuje
  await page.unroute("**/api/**");
  await expect(page.getByRole("heading", { name: "Przepisy" })).toBeVisible({ timeout: 10_000 });
  await expect(page.getByRole("heading", { name: "Smok warzy nową miksturę" })).toHaveCount(0);
});

test("błąd AI (502 z opisem) nie zasłania aplikacji ekranem aktualizacji", async ({ page }) => {
  await login(page);
  await page.route("**/api/recipes/stats", (route) => route.fulfill({ status: 502, json: { detail: "Gemini nie odpowiada" } }));
  await page.route("**/api/recipes?**", (route) => route.fulfill({ status: 502, json: { detail: "Gemini nie odpowiada" } }));
  await page.reload();
  await page.waitForTimeout(1000);
  await expect(page.getByRole("heading", { name: "Smok warzy nową miksturę" })).toHaveCount(0);
});

// Przeciągnięcie palcem (zdarzenia dotyku jak na iPhonie, nie myszą)
async function touchDrag(page: Page, from: { x: number; y: number }, toY: number) {
  const cdp = await page.context().newCDPSession(page);
  const point = (y: number) => [{ x: from.x, y, id: 1 }];
  await cdp.send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: point(from.y) });
  const steps = 12;
  for (let i = 1; i <= steps; i++) {
    await cdp.send("Input.dispatchTouchEvent", { type: "touchMove", touchPoints: point(from.y + ((toY - from.y) * i) / steps) });
    await page.waitForTimeout(16);
  }
  await cdp.send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
}

test("sekcje: kroki i składniki w sekcjach, przeciąganie kroku palcem", async ({ page }) => {
  const { id } = await addRecipe("Ziemniaki z kapustą", ["1 kg ziemniaków", "500 g kapusty kiszonej"], [
    "Odlej wodę i utłucz ziemniaki.",
    "Ugotuj ziemniaki do miękkości.",
    "Duś kapustę 30 min.",
  ]);
  await login(page);
  await page.goto(`/przepis/${id}/edytuj`);
  const stepFields = page.locator(".step-row textarea");
  await expect(stepFields.first()).toHaveValue("Odlej wodę i utłucz ziemniaki.");

  // Krok 1 przeciągnięty za numer pod krok 2
  const handle = page.locator(".step-row .step-number").first();
  await handle.scrollIntoViewIfNeeded();
  const box = (await handle.boundingBox())!;
  const second = (await page.locator(".step-row").nth(1).boundingBox())!;
  await touchDrag(page, { x: box.x + box.width / 2, y: box.y + box.height / 2 }, second.y + second.height * 0.8);
  await expect(stepFields.first()).toHaveValue("Ugotuj ziemniaki do miękkości.");
  await expect(stepFields.nth(1)).toHaveValue("Odlej wodę i utłucz ziemniaki.");

  // Sekcja na końcu kroków, potem przeniesiona nad pierwszy krok
  const addStepSection = page.locator(".add-buttons").nth(1).getByRole("button", { name: "+ Sekcja" });
  await addStepSection.click();
  await page.getByLabel("Nazwa sekcji").last().fill("Kapusta");
  // Pusty krok dodany z sekcją usuwamy, a "Duś kapustę" (krok 3) przenosimy pod nagłówek
  await page.locator(".step-row").last().getByRole("button", { name: "Usuń" }).click();
  const third = page.locator(".step-row .step-number").nth(2);
  await third.scrollIntoViewIfNeeded();
  const thirdBox = (await third.boundingBox())!;
  const heading = (await page.locator(".section-row").last().boundingBox())!;
  await touchDrag(page, { x: thirdBox.x + thirdBox.width / 2, y: thirdBox.y + thirdBox.height / 2 }, heading.y + heading.height + 30);
  await expect(page.locator(".step-row textarea").last()).toHaveValue("Duś kapustę 30 min.");

  // Sekcja w składnikach
  await page.locator(".add-buttons").first().getByRole("button", { name: "+ Sekcja" }).click();
  await page.getByLabel("Nazwa sekcji").first().fill("Kapusta");
  await page.getByPlaceholder("np. 200 g mąki").last().fill("1 cebula");
  await page.screenshot({ path: "test-results/sekcje-edycja.png", fullPage: true });

  await page.getByRole("button", { name: "Zapisz" }).click();
  await expect(page.getByRole("heading", { name: "Ziemniaki z kapustą" })).toBeVisible();
  await expect(page.locator("h3.section-title", { hasText: "Kapusta" })).toHaveCount(2);
  await expect(page.locator(".steps li p").first()).toHaveText("Ugotuj ziemniaki do miękkości.");
  await page.screenshot({ path: "test-results/sekcje-przepis.png", fullPage: true });

  // Po ponownym otwarciu edycji sekcje wracają jako nagłówki
  await page.goto(`/przepis/${id}/edytuj`);
  await expect(page.getByLabel("Nazwa sekcji")).toHaveCount(2);
});

test("przegląd sekcji: obok siebie teraz i propozycja AI, Akceptuj zapisuje, Pomiń przechodzi dalej", async ({ page }) => {
  const a = await addRecipe("Kotlet z ziemniakami", ["2 kotlety schabowe", "1 jajko", "1 kg ziemniaków"], ["Odlej wodę i utłucz ziemniaki.", "Ugotuj ziemniaki.", "Usmaż kotlety."]);
  const b = await addRecipe("Gulasz z kaszą", ["500 g wołowiny", "1 cebula", "200 g kaszy"], ["Duś mięso.", "Ugotuj kaszę."]);
  await login(page);
  // AI podmieniamy: kolejka to tylko te dwa przepisy, propozycja dzieli na części
  await page.route("**/api/recipes/sections/todo", (route) =>
    route.fulfill({ json: [a, b].map((r) => ({ id: r.id, title: r.id === a.id ? "Kotlet z ziemniakami" : "Gulasz z kaszą" })) }),
  );
  await page.route(/\/api\/recipes\/\d+\/sections$/, async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    route.fulfill({
      json: { ingredient_order: [2, 0, 1], ingredient_sections: ["Ziemniaki", "Kotlety", "Kotlety"], step_order: [1, 0, 2], step_sections: ["Ziemniaki", "Ziemniaki", "Kotlety"] },
    });
  });
  await page.goto("/sekcje");
  await expect(page.getByRole("link", { name: "Kotlet z ziemniakami" })).toBeVisible();
  await expect(page.getByText("1 z 2")).toBeVisible();
  const after = page.locator(".compare-after");
  await expect(after.locator(".section-title").first()).toHaveText("Ziemniaki");
  await expect(after.locator("li.moved")).toHaveCount(2);
  await page.screenshot({ path: "test-results/sekcje-przeglad.png" });

  await page.getByRole("button", { name: "✓ Akceptuj" }).click();
  await expect(page.getByRole("link", { name: "Gulasz z kaszą" })).toBeVisible();
  const saved = await (await server.get(`/api/recipes/${a.id}`)).json();
  expect(saved.steps.map((s: { text: string }) => s.text)).toEqual(["Ugotuj ziemniaki.", "Odlej wodę i utłucz ziemniaki.", "Usmaż kotlety."]);
  expect(saved.ingredients[0].section).toBe("Ziemniaki");

  // Gulasz ma 2 kroki, a propozycja 3 - serwer odmawia, więc go pomijamy
  await page.getByRole("button", { name: "✕ Pomiń" }).click();
  await expect(page.getByText("Wszystkie przejrzane")).toBeVisible();
  await expect(page.getByRole("button", { name: /Przejrzyj jeszcze raz pominięte \(1\)/ })).toBeVisible();
});

test("paragon: włączony w Ustawieniach, AI odczytuje, poprawiasz nazwę i dodajesz do spiżarni", async ({ page }) => {
  await server.put("/api/pantry", { data: { names: [] } });
  // Serwer testowy nie ma klucza AI - odpowiedzi z odczytu paragonu podstawiamy
  await page.route("**/api/receipts/settings", (route) =>
    route.fulfill({ json: { enabled: true, used_today: 0, daily_limit: 10, ai_enabled: true } }),
  );
  await page.route("**/api/receipts", (route) =>
    route.fulfill({ status: 202, json: { id: 7, status: "running", error: "", store: "", items: [] } }),
  );
  await page.route("**/api/receipts/7", (route) =>
    route.fulfill({
      json: {
        id: 7, status: "done", error: "", store: "Biedronka",
        items: [
          { raw: "SER GOUDA PLAST 150G", name: "ser gouda", amount: 150, unit: "g", food: true, days: 14, known: false },
          { raw: "MLEKO UHT 3,2% 1L", name: "mleko", amount: 1, unit: "l", food: true, days: 5, known: true },
          { raw: "PLYN DO NACZYN", name: "płyn do naczyń", amount: null, unit: "", food: false, days: null, known: false },
          { raw: "WARZYWA LUZ", name: "", amount: null, unit: "", food: true, days: null, known: false },
        ],
      },
    }),
  );
  await login(page);
  await page.goto("/zakupy?widok=dom");
  await page.locator('input[type="file"]').setInputFiles({ name: "paragon.jpg", mimeType: "image/jpeg", buffer: Buffer.from("jpeg") });
  const sheet = page.getByRole("dialog");
  await expect(sheet.getByText("Z paragonu · Biedronka")).toBeVisible({ timeout: 10_000 });
  // Zaznaczone jest jedzenie z nazwą; chemia i nieznane - nie
  await expect(sheet.getByRole("button", { name: "Dodaj 2 do „W domu”" })).toBeVisible();
  await sheet.locator(".receipt-name").first().fill("ser żółty");
  await page.screenshot({ path: "test-results/paragon.png" });
  await sheet.getByRole("button", { name: "Dodaj 2 do „W domu”" }).click();
  await expect(page.getByText("Dodano do „W domu”: 2")).toBeVisible();
  await expect(page.locator(".swipe-row", { hasText: "ser żółty" })).toBeVisible();
  await expect(page.locator(".swipe-row", { hasText: "mlek" })).toContainText("za 5 dni");
  await page.screenshot({ path: "test-results/w-domu.png" });
});

test("paragon: długą listę przewija się palcem, panel zamyka się dopiero od jej początku", async ({ page }) => {
  // Ekran aplikacji z ikony (bez pasków Safari): panel mieści się cały, przewija się tylko lista w środku
  await page.setViewportSize({ width: 390, height: 844 });
  await page.route("**/api/receipts/settings", (route) =>
    route.fulfill({ json: { enabled: true, used_today: 0, daily_limit: 10, ai_enabled: true } }),
  );
  const items = Array.from({ length: 24 }, (_, i) => ({ raw: `PRODUKT ${i + 1}`, name: `produkt ${i + 1}`, amount: 1, unit: "szt.", food: true, days: null, known: true }));
  await page.route("**/api/receipts", (route) => route.fulfill({ status: 202, json: { id: 8, status: "done", error: "", store: "Lidl", items } }));
  await login(page);
  await page.goto("/zakupy?widok=dom");
  await page.locator('input[type="file"]').setInputFiles({ name: "paragon.jpg", mimeType: "image/jpeg", buffer: Buffer.from("jpeg") });
  const sheet = page.getByRole("dialog");
  const list = sheet.locator(".receipt-list");
  await expect(list.locator("li")).toHaveCount(24);
  const top = () => list.evaluate((el) => el.scrollTop);
  // Panel dojechał na miejsce (wysuwa się przez chwilę)
  await expect(sheet).toBeVisible();
  await page.waitForTimeout(350);
  const box = (await list.boundingBox())!;
  const x = box.x + box.width / 2;
  const [high, low] = [box.y + 30, box.y + box.height - 30];
  // Palec w górę: lista jedzie dalej
  for (let i = 0; i < 8; i++) await touchDrag(page, { x, y: low }, high);
  await expect(list.locator("li").last()).toBeInViewport();
  const bottom = await top();
  expect(bottom).toBeGreaterThan(500);
  // Palec w dół: najpierw wraca lista, panel zostaje
  await touchDrag(page, { x, y: high }, low);
  await expect.poll(top).toBeLessThan(bottom - 100);
  await expect(sheet).toHaveCSS("transform", "none");
  await expect(sheet).toBeVisible();
  // Od początku listy ten sam ruch zamyka panel, jak w innych panelach
  await list.evaluate((el) => el.scrollTo(0, 0));
  await touchDrag(page, { x, y: high }, low);
  await expect(sheet).toHaveCount(0);
});

// Przesunięcie wiersza palcem w lewo (usunięcie pozycji)
async function swipeAway(page: Page, row: Locator) {
  const box = (await row.boundingBox())!;
  const cdp = await page.context().newCDPSession(page);
  const point = (x: number) => [{ x, y: box.y + box.height / 2, id: 1 }];
  const from = box.x + box.width - 30;
  await cdp.send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: point(from) });
  for (let i = 1; i <= 10; i++) {
    await cdp.send("Input.dispatchTouchEvent", { type: "touchMove", touchPoints: point(from - 18 * i) });
    await page.waitForTimeout(16);
  }
  await cdp.send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
}

// Przytrzymanie palcem (pół sekundy) - jak na iPhonie
async function touchHold(page: Page, target: { x: number; y: number }) {
  const cdp = await page.context().newCDPSession(page);
  await cdp.send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [{ ...target, id: 1 }] });
  await page.waitForTimeout(700);
  await cdp.send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
}

test("zmiana tekstu pozycji na liście zakupów i nazwy w spiżarni (przytrzymanie)", async ({ page }) => {
  await server.post("/api/shopping/clear", { params: { only_checked: "false" } });
  await server.put("/api/pantry", { data: { names: ["mlekoo"] } });
  await server.post("/api/shopping", { data: { text: "Sok z cytryny" } });
  await login(page);
  await page.goto("/zakupy");
  const row = page.locator(".swipe-row", { hasText: "Sok z cytryny" });
  await expect(row).toBeVisible();
  const box = (await row.boundingBox())!;
  await touchHold(page, { x: box.x + box.width / 2, y: box.y + box.height / 2 });
  // Przytrzymanie nie odhacza, tylko otwiera panel z tekstem pozycji
  const sheet = page.getByRole("dialog", { name: "Zmień pozycję" });
  await expect(sheet.getByRole("textbox")).toHaveValue("Sok z cytryny");
  // Pole ma fokus od razu (na iPhonie: klawiatura wysuwa się bez stuknięcia w pole)
  await expect(sheet.getByRole("textbox")).toBeFocused();
  await expect(page.getByText("Kupione: Sok z cytryny")).toHaveCount(0);
  await sheet.getByRole("textbox").fill("Sok z pomarańczy 1 l");
  await page.screenshot({ path: "test-results/zmien-pozycje.png" });
  await sheet.getByRole("button", { name: "Zapisz" }).click();
  await expect(page.locator(".swipe-row", { hasText: "Sok z pomarańczy 1 l" })).toBeVisible();
  await expect(page.locator(".swipe-row", { hasText: "Sok z cytryny" })).toHaveCount(0);
  await expect(page.locator(".swipe-row", { hasText: "Sok z pomarańczy 1 l" })).not.toHaveClass(/done/);
  const items = (await (await server.get("/api/shopping")).json()) as { text: string }[];
  expect(items.map((i) => i.text)).toEqual(["Sok z pomarańczy 1 l"]);

  // Spiżarnia: „Zmień nazwę” w panelu terminu
  await page.getByRole("button", { name: /W domu/ }).click();
  await page.locator(".swipe-row", { hasText: "mlekoo" }).click();
  await page.getByRole("dialog").getByRole("button", { name: /Zmień nazwę/ }).click();
  const rename = page.getByRole("dialog", { name: "Zmień nazwę" });
  await expect(rename.getByRole("textbox")).toBeFocused();
  await rename.getByRole("textbox").fill("mleko");
  await rename.getByRole("button", { name: "Zapisz" }).click();
  await expect(page.locator(".swipe-row .item-text", { hasText: /^mleko$/ })).toBeVisible();
  await expect(page.locator(".swipe-row", { hasText: "mlekoo" })).toHaveCount(0);
});

test("porządki: podwójne składniki - wybór nazw do połączenia i nazwy, która zostaje", async ({ page }) => {
  await addRecipe("Kompot rabarbarowy", ["rabarbar"], ["Gotuj."]);
  await addRecipe("Ciasto z rabarbarem", ["rabarbary"], ["Piecz."]);
  await addRecipe("Konfitura z rabarbaru", ["rabarbaru"], ["Smaż."]);
  await login(page);
  await page.goto("/ustawienia/porzadki");
  await page.getByRole("button", { name: "🧹 Znajdź podwójne składniki" }).click();
  const card = page.locator(".duplicate-card", { hasText: "rabarbar" });
  await expect(card.locator(".chip")).toHaveCount(3);
  // Karta mieści się w szerokości ekranu (tekst się zawija)
  const box = await card.boundingBox();
  expect(box!.x + box!.width).toBeLessThanOrEqual(page.viewportSize()!.width);
  await card.locator(".chip", { hasText: "rabarbaru" }).click();
  await card.getByLabel("Zostaje nazwa").selectOption("rabarbary");
  await card.getByRole("button", { name: "Połącz (2)" }).click();
  await expect(page.getByText("Połączono w „rabarbary”.")).toBeVisible();
  // "rabarbaru" nie zostało połączone - dalej jest osobno
  await page.getByRole("button", { name: "🧹 Znajdź podwójne składniki" }).click();
  const again = page.locator(".duplicate-card", { hasText: "rabarbar" });
  await expect(again.locator(".chip")).toHaveText([/rabarbary/, /rabarbaru/]);
  await again.getByRole("button", { name: "To różne produkty" }).click();
  await expect(page.locator(".duplicate-card", { hasText: "rabarbar" })).toHaveCount(0);
  // Wybór jest zapamiętany: kolejne wyszukiwanie nie pokazuje tej pary znowu
  // (inne testy też dodają składniki, więc nie zakładamy pustej listy - tylko brak tej pary)
  const responded = page.waitForResponse("**/api/ingredients/duplicates");
  await page.getByRole("button", { name: "🧹 Znajdź podwójne składniki" }).click();
  await responded;
  await expect(page.getByRole("button", { name: "🧹 Znajdź podwójne składniki" })).toBeVisible();
  await expect(page.locator(".duplicate-card", { hasText: "rabarbar" })).toHaveCount(0);
});

test("start: ekran z logo, a potem lista od razu z pamięci telefonu", async ({ page }) => {
  // Pierwsze otwarcie: serwer odpowiada wolno - widać ekran ładowania ze smokiem, nie goły napis
  await page.route("**/api/auth/status", async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 1500));
    await route.continue().catch(() => undefined);
  });
  await page.goto("/");
  await expect(page.getByText("Smocza strawa")).toBeVisible();
  await expect(page.locator(".boot-logo")).toBeVisible();
  await page.getByPlaceholder("Hasło").fill("test");
  await page.getByRole("button", { name: "Zaloguj" }).click();
  await expect(page.getByText("Naleśniki")).toBeVisible();

  // Kolejne otwarcie: serwer (np. Tailscale) wolno odpowiada, a lista jest od razu
  await page.route("**/api/**", async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 4000));
    await route.continue().catch(() => undefined);
  });
  await page.reload();
  await expect(page.getByText("Naleśniki")).toBeVisible({ timeout: 2000 });
});

test("górny pasek przepisu zostaje na górze z pełnym tłem (bez rozmycia przycisków)", async ({ page }) => {
  const steps = Array.from({ length: 30 }, (_, i) => `Krok numer ${i + 1}, długi opis, żeby strona się przewijała.`);
  const { id } = await addRecipe("Długi przepis do paska", ["1 jajko"], steps);
  await login(page);
  await page.goto(`/przepis/${id}`);
  const bar = page.locator(".recipe > .topbar");
  await expect(bar.getByRole("button", { name: "‹ Wróć" })).toBeVisible();
  // Pełne tło, nie przezroczyste - Safari na iPhonie nie rozmywa wtedy przycisków
  const bg = await bar.evaluate((el) => getComputedStyle(el).backgroundColor);
  expect(bg).not.toBe("rgba(0, 0, 0, 0)");
  expect((await bar.boundingBox())!.y).toBeLessThanOrEqual(0.5);
  await page.mouse.wheel(0, 1500);
  await expect.poll(() => page.evaluate(() => window.scrollY)).toBeGreaterThan(500);
  expect((await bar.boundingBox())!.y).toBeLessThanOrEqual(0.5);
  await expect(bar.getByRole("button", { name: "‹ Wróć" })).toBeInViewport();
});

test("pasek pod paskiem stanu: stały, pełna szerokość, jednolite tło (iOS 26 nie rozmywa góry)", async ({ page }) => {
  await login(page);
  for (const path of ["/", "/dodaj", "/zakupy"]) {
    await page.goto(path);
    const band = page.locator(".top-edge");
    await expect(band).toHaveCount(1);
    const style = await band.evaluate((el) => {
      const s = getComputedStyle(el);
      return { position: s.position, top: s.top, bg: s.backgroundColor, events: s.pointerEvents, width: el.getBoundingClientRect().width };
    });
    expect(style.position).toBe("fixed");
    expect(style.top).toBe("0px");
    expect(style.bg).not.toBe("rgba(0, 0, 0, 0)");
    expect(style.events).not.toBe("none");
    expect(style.width).toBe(page.viewportSize()!.width);
  }
  // W aplikacji z ekranu głównego iOS 26 podaje safe-area-inset-top = 0, a pasek musi mieć > 10 px
  const standaloneRule = await page.evaluate(() =>
    [...document.styleSheets].flatMap((sheet) => [...sheet.cssRules]).some(
      (rule) => rule instanceof CSSMediaRule && rule.conditionText.includes("display-mode: standalone") && rule.cssText.includes("12px"),
    ),
  );
  expect(standaloneRule).toBe(true);
  // Tryb aplikacji (reguły z @media display-mode: standalone włączone na stałe): pasek 12 px
  // nie zasłania nagłówka, a nad nagłówkiem nie ma zbędnego odstępu
  await page.goto("/dodaj");
  await page.evaluate(() => {
    for (const sheet of [...document.styleSheets]) {
      for (const rule of [...sheet.cssRules]) {
        if (rule instanceof CSSMediaRule && rule.conditionText.includes("display-mode: standalone")) {
          for (const inner of [...rule.cssRules]) sheet.insertRule(inner.cssText, sheet.cssRules.length);
        }
      }
    }
  });
  expect((await page.locator(".top-edge").boundingBox())!.height).toBe(12);
  // Pasek ma kolor tła dla Safari, ale go nie widać (background-clip: text), więc tytuł może być tuż pod paskiem stanu
  expect(await page.locator(".top-edge").evaluate((el) => getComputedStyle(el).backgroundClip)).toBe("text");
  const titleY = (await page.getByRole("heading", { name: "Dodaj przepis" }).boundingBox())!.y;
  expect(titleY).toBeGreaterThan(2);
  expect(titleY).toBeLessThan(12);
});

test("ten sam odstęp pod nagłówkiem na każdym ekranie (aplikacja z ekranu głównego)", async ({ page }) => {
  await login(page);
  for (const path of ["/", "/dodaj", "/zakupy", "/plan", "/ustawienia"]) {
    await page.goto(path);
    await expect(page.locator(".page .topbar")).toBeVisible();
    await page.evaluate(() => {
      for (const sheet of [...document.styleSheets]) {
        for (const rule of [...sheet.cssRules]) {
          if (rule instanceof CSSMediaRule && rule.conditionText.includes("display-mode: standalone")) {
            for (const inner of [...rule.cssRules]) sheet.insertRule(inner.cssText, sheet.cssRules.length);
          }
        }
      }
    });
    const gap = await page.locator(".page .topbar").evaluate((bar) => {
      const next = bar.nextElementSibling as HTMLElement;
      const content = next.classList.contains("search") ? next.querySelector("input")! : next;
      return content.getBoundingClientRect().top - bar.getBoundingClientRect().bottom;
    });
    expect(Math.round(gap), path).toBe(8);
    expect((await page.locator(".page .topbar").boundingBox())!.height, path).toBeLessThanOrEqual(36);
  }
  expect(await page.goto("/").then(() => page.locator(".head-chip-emoji").evaluate((el) => getComputedStyle(el).lineHeight))).toBe("17px");
});

test("czat: odpowiedź nie ginie po przejściu na inną zakładkę, wielkość czatu z Ustawień", async ({ page }) => {
  // AI włączone na niby; odpowiedź przychodzi po chwili, gdy jesteśmy już na innej zakładce
  await page.route("**/api/auth/status", async (route) => {
    const response = await route.fetch();
    route.fulfill({ response, json: { ...(await response.json()), ai_enabled: true } });
  });
  let calls = 0;
  await page.route("**/api/chat", async (route) => {
    calls++;
    await new Promise((r) => setTimeout(r, 1500));
    route.fulfill({ json: { text: "Może owsianka z owocami?", new_recipe: null, recipes: [] } });
  });
  await login(page);
  await page.getByRole("link", { name: "Czat" }).click();
  await page.getByLabel("Wiadomość").fill("Coś zdrowego na śniadanie");
  await page.getByRole("button", { name: "Wyślij" }).click();
  await expect(page.getByRole("status", { name: "Myślę…" })).toBeVisible();
  await page.getByRole("link", { name: "Zakupy" }).click();
  await expect(page.getByRole("heading", { name: "Zakupy" })).toBeVisible();
  await page.getByRole("link", { name: "Czat" }).click();
  await expect(page.getByText("Coś zdrowego na śniadanie")).toBeVisible();
  await expect(page.getByText("Może owsianka z owocami?")).toBeVisible();
  expect(calls).toBe(1);

  // Czat ma własną grupę w Ustawieniach → Wygląd
  const bubble = page.locator(".bubble.assistant").first();
  expect(await bubble.evaluate((e) => getComputedStyle(e).fontSize)).toBe("15.2px");
  await page.goto("/ustawienia/wyglad");
  const smaller = page.getByRole("button", { name: "Czat: mniejsze" });
  await smaller.click();
  await smaller.click();
  await expect(page.getByLabel("Czat: wielkość")).toHaveText("85%");
  expect(await page.locator(".scale-preview .bubble.user").evaluate((e) => getComputedStyle(e).fontSize)).toBe("13.6px");
  // Rozmowa przetrwała też przeładowanie aplikacji
  await page.goto("/czat");
  await expect(page.getByText("Może owsianka z owocami?")).toBeVisible();
  expect(await bubble.evaluate((e) => getComputedStyle(e).fontSize)).toBe("13.6px");
  await page.screenshot({ path: "test-results/czat-po.png" });
  await page.getByRole("button", { name: "Nowa rozmowa" }).click();
  await page.goto("/ustawienia/wyglad");
  await page.getByRole("button", { name: "Przywróć domyślne" }).click();
});

test("czat: przepis zapisany z rozmowy nie zapisuje się drugi raz po powrocie na Czat", async ({ page }) => {
  await page.route("**/api/auth/status", async (route) => {
    const response = await route.fetch();
    route.fulfill({ response, json: { ...(await response.json()), ai_enabled: true } });
  });
  const { id } = await addRecipe("Owsianka z gruszką", ["100 g płatków owsianych"], ["Gotuj 5 min."]);
  const recipe = { title: "Owsianka z gruszką", description: "", servings: "2 porcje", ingredients: [{ text: "100 g płatków owsianych" }], steps: [{ text: "Gotuj 5 min." }] };
  const { late, release } = slowNetwork();
  let questions = 0;
  await page.route("**/api/chat", async (route) => {
    if (++questions === 1) return route.fulfill({ json: { text: "Może owsianka?", new_recipe: recipe, recipes: [] } });
    await late;
    await route.fulfill({ json: { text: "Tak, także na zimno.", new_recipe: null, recipes: [] } });
  });
  let saves = 0;
  await page.route("**/api/chat/save", async (route) => {
    saves++;
    // Zapis trwa chwilę - w tym czasie wychodzimy z czatu
    await new Promise((r) => setTimeout(r, 1000));
    await route.fulfill({ status: 201, json: { id } });
  });
  await login(page);
  await page.getByRole("link", { name: "Czat" }).click();
  await page.getByLabel("Wiadomość").fill("Coś na śniadanie");
  await page.getByRole("button", { name: "Wyślij" }).click();
  const save = page.getByRole("button", { name: "💾 Zapisz przepis" });
  await expect(save).toBeVisible();
  // Zapis w trakcie odpowiedzi na następne pytanie
  await page.getByLabel("Wiadomość").fill("Da się ją zjeść na zimno?");
  await page.getByRole("button", { name: "Wyślij" }).click();
  await save.click();
  await page.getByRole("link", { name: "Zakupy" }).click();
  await expect(page.getByRole("heading", { name: "Zakupy" })).toBeVisible();
  await expect.poll(() => page.evaluate(() => localStorage.getItem("chat-messages"))).toContain("savedId");
  release();
  await page.getByRole("link", { name: "Czat" }).click();
  await expect(page.getByText("Tak, także na zimno.")).toBeVisible();
  const open = page.getByRole("link", { name: "✅ Zapisany - otwórz przepis" });
  await expect(open).toBeVisible();
  await expect(page.getByRole("button", { name: "💾 Zapisz przepis" })).toHaveCount(0);
  // Także po zamknięciu i otwarciu aplikacji
  await page.reload();
  await expect(open).toBeVisible();
  expect(saves).toBe(1);
  await open.click();
  await expect(page.getByRole("heading", { name: "Owsianka z gruszką" })).toBeVisible();
  // Usunięty przepis znowu można zapisać z rozmowy
  await page.getByRole("button", { name: "Więcej akcji" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Usuń" }).click();
  await expect(page.getByRole("status")).toContainText("Usunięto „Owsianka z gruszką”");
  await page.getByRole("link", { name: "Czat" }).click();
  await expect(page.getByRole("button", { name: "💾 Zapisz przepis" })).toBeVisible({ timeout: 10_000 });
});

test("motyw: wybór w Wyglądzie zmienia kolory od razu i zostaje po ponownym otwarciu", async ({ page }) => {
  await login(page);
  await page.goto("/ustawienia/wyglad");
  const bg = () => page.evaluate(() => getComputedStyle(document.body).backgroundColor);
  const before = await bg();
  await page.getByRole("radio", { name: /Leśne zioła/ }).click();
  await expect(page.getByRole("radio", { name: /Leśne zioła/ })).toHaveAttribute("aria-checked", "true");
  await page.getByRole("button", { name: "Ciemny" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-scheme", "dark");
  await expect.poll(bg).toBe("rgb(17, 24, 19)");
  expect(before).not.toBe("rgb(17, 24, 19)");
  // Zostaje po przeładowaniu, na każdym ekranie
  await page.goto("/");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "las");
  await expect.poll(bg).toBe("rgb(17, 24, 19)");
  // Efekty: "Na bogato" pokazuje drobinki na każdym ekranie, "Bez" je chowa
  await page.goto("/ustawienia/wyglad");
  await page.getByRole("button", { name: "Na bogato" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-fx", "bold");
  await expect(page.locator(".ambient")).toBeVisible();
  await page.getByRole("button", { name: "Bez", exact: true }).click();
  await expect(page.locator(".ambient")).toBeHidden();
  await page.getByRole("button", { name: "Subtelne" }).click();
  // Powrót do domyślnego, żeby nie zmieniać innych testów
  await page.getByRole("radio", { name: /Klasyczny/ }).click();
  await page.getByRole("button", { name: "Jak w telefonie" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-scheme", "light");
});

test("co ugotuję i promocje: zapamiętane wyniki od razu, a bez nich błąd zamiast wiecznego ładowania", async ({ page }) => {
  const promo = {
    id: 1, store: "Biedronka", name: "Mleko UHT 3,2%", category: "jedzenie", ingredient: "mleko", price: "1,99 zł", note: "",
    leaflet: "Gazetka", valid_from: null, valid_to: null, discount: 0, aisle: "Nabiał i jajka", aisle_order: 4, image_url: "",
    key: "mleko", favorite: false,
  };
  let hang = false;
  // Gdy serwer „wisi” (np. aktualizacja dodatku), odpowiedź nie przychodzi wcale
  const maybeHang = (json: unknown) => (route: Route) => (hang ? new Promise<void>(() => {}) : route.fulfill({ json }));
  await page.route("**/api/promotions", maybeHang([promo]));
  await page.route("**/api/promotions/favorites", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/promotions/status", (route) =>
    route.fulfill({ json: { stores: ["Biedronka"], running: false, progress: "", last_check: null, errors: [], leaflets: [] } }),
  );
  await page.route("**/api/pantry/items", async (route) => (hang ? new Promise<void>(() => {}) : route.fallback()));

  await login(page);
  await page.getByRole("button", { name: "Więcej" }).click();
  await page.getByRole("link", { name: "Promocje" }).click();
  await expect(page.locator(".promo-row")).toHaveCount(1);
  await page.getByRole("link", { name: "Co ugotuję?" }).click();
  await expect(page.getByRole("heading", { name: "Z tego, co masz w domu" })).toBeVisible();

  // Serwer przestaje odpowiadać - oba ekrany i tak od razu pokazują ostatnie wyniki
  hang = true;
  await page.reload();
  await expect(page.getByRole("heading", { name: "Z tego, co masz w domu" })).toBeVisible();
  await page.goto("/promocje");
  await expect(page.locator(".promo-row")).toHaveCount(1);

  // Bez zapamiętanych danych i z błędem serwera: komunikat i „Spróbuj ponownie” zamiast „Ładowanie…”
  hang = false;
  await offlineData(page, "screen-cache:promotions", true);
  await page.route("**/api/promotions", (route) => route.fulfill({ status: 500, json: { detail: "Błąd serwera" } }));
  await page.reload();
  await expect(page.getByText("Błąd serwera")).toBeVisible();
  await page.route("**/api/promotions", (route) => route.fulfill({ json: [promo] }));
  await page.getByRole("button", { name: "↻ Spróbuj ponownie" }).click();
  await expect(page.locator(".promo-row")).toHaveCount(1);
});

test("pasek szukania: przezroczysty pod nagłówkiem, pełniejsze tło dopiero po przyklejeniu", async ({ page }) => {
  await login(page);
  const search = page.locator(".search.sticky");
  await expect(search).not.toHaveClass(/stuck/);
  await page.evaluate(() => {
    document.body.style.paddingBottom = "3000px";
    window.scrollTo(0, 600);
  });
  await expect(search).toHaveClass(/stuck/);
  await page.evaluate(() => window.scrollTo(0, 0));
  await expect(search).not.toHaveClass(/stuck/);
});

// Przepis z sekcjami jak szarlotka z audytu: masło i mąka są i w "Cieście", i w "Kruszonce"
async function addSzarlotka() {
  const ingredient = (text: string, name: string, section: string) => ({ text, name, section });
  return addRecipe("Szarlotka z sekcjami", [], [], {
    servings: "8",
    prep_minutes: 30,
    ingredients: [
      ingredient("300 g mąki pszennej", "mąka pszenna", "Ciasto"),
      ingredient("200 g masła", "masło", "Ciasto"),
      ingredient("100 g cukru", "cukier", "Ciasto"),
      ingredient("2 jajka", "jajka", "Ciasto"),
      ingredient("1,5 kg jabłek", "jabłka", "Nadzienie"),
      ingredient("50 g masła", "masło", "Kruszonka"),
      ingredient("80 g mąki", "mąka", "Kruszonka"),
    ],
    steps: [
      { text: "Zagnieść ciasto z mąki, masła, cukru i jajek. Schłodzić 30 min w lodówce.", section: "Ciasto" },
      { text: "Jabłka obrać i dusić 10 min.", section: "Nadzienie" },
      { text: "Masło zetrzeć z mąką.", section: "Kruszonka" },
    ],
  });
}

test("tryb gotowania: składniki z sekcji kroku, odmiana „cukru” i minutnik nie zasłania kroku", async ({ page }) => {
  const { id } = await addSzarlotka();
  await login(page);
  await page.goto(`/przepis/${id}/gotuj`);
  await page.getByRole("button", { name: "Zaczynamy ›" }).click();
  const used = page.locator(".step-ingredients li");
  await expect(used).toHaveText(["300 g mąki pszennej", "200 g masła", "100 g cukru", "2 jajka"]);

  await page.getByRole("button", { name: "⏱ Minutnik 30 min" }).click();
  const bar = page.locator(".timers");
  // W trybie gotowania tego przepisu sam krok, bez ucinanej nazwy przepisu
  await expect(bar.locator(".timer-label")).toHaveText("Krok 1 · 30 min");
  const barTop = (await bar.boundingBox())!.y;
  // Treść kończy się nad paskiem, przycisk minutnika kroku da się stuknąć
  const body = (await page.locator(".cooking-body").boundingBox())!;
  expect(body.y + body.height).toBeLessThanOrEqual(barTop + 1);
  const button = page.getByRole("button", { name: "⏱ Minutnik 30 min" });
  await button.scrollIntoViewIfNeeded();
  const box = (await button.boundingBox())!;
  expect(box.y + box.height).toBeLessThanOrEqual(barTop + 1);
  await page.screenshot({ path: "test-results/tryb-gotowania-sekcje.png" });
  await page.getByRole("button", { name: "Dalej ›" }).click();
  await page.getByRole("button", { name: "Dalej ›" }).click();
  await expect(used).toHaveText(["50 g masła", "80 g mąki"]);
  await page.getByRole("button", { name: "Zamknij minutnik" }).click();
});

test("przepis: porcje słownie, „Nie wygaszaj” w menu ⋯, niski pasek zdjęcia, „Gotuj” nad minutnikiem", async ({ page }) => {
  const { id } = await addSzarlotka();
  // Telefon pozwala trzymać włączony ekran (Chromium w testach nie zawsze)
  await page.addInitScript(() => {
    Object.defineProperty(navigator, "wakeLock", { configurable: true, value: { request: async () => ({ release: async () => {} }) } });
  });
  await server.put("/api/pantry", { data: { names: ["mąka pszenna"] } });
  await login(page);
  await page.goto(`/przepis/${id}`);
  await expect(page.getByText(/^8 porcji · /)).toBeVisible();

  // Bez zdjęcia: jedna linia, nie duża ramka
  const photo = page.getByRole("button", { name: "🔍 Znajdź zdjęcie w internecie" });
  expect((await photo.boundingBox())!.height).toBeLessThan(60);

  // "brak": kreska z lewej nie przesuwa kółka
  const checkX = async (text: string) => (await page.locator(".ingredients li", { hasText: text }).locator(".check").boundingBox())!.x;
  await expect(page.locator(".ingredients li.missing", { hasText: "200 g masła" })).toBeVisible();
  expect(await checkX("200 g masła")).toBe(await checkX("300 g mąki pszennej"));

  // Zamiast pola na stronie - pozycja w menu ⋯
  await expect(page.getByText("Nie wygaszaj ekranu")).toHaveCount(0);
  await page.getByRole("button", { name: "Więcej akcji" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Nie wygaszaj: wył." }).click();
  await expect(page.getByRole("status")).toContainText("Ekran nie zgaśnie");
  await page.getByRole("button", { name: "Więcej akcji" }).click();
  await expect(page.getByRole("dialog").getByRole("button", { name: "Nie wygaszaj: wł." })).toHaveAttribute("aria-pressed", "true");
  await page.mouse.click(200, 100);
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await page.screenshot({ path: "test-results/przepis-bez-zdjecia.png" });

  // "Gotuj" z napisem na górze, po przewinięciu sama ikona
  const fab = page.locator(".fab");
  await expect(fab.locator(".fab-label")).toBeVisible();
  await page.evaluate(() => window.scrollTo(0, 400));
  await expect(fab.locator(".fab-label")).toBeHidden();

  // Minutnik ma całą szerokość i krótki opis, "Gotuj" stoi nad nim
  await page.getByRole("button", { name: "⏱ 30 min" }).click();
  const timer = page.locator(".timers .timer");
  await expect(timer.locator(".timer-label")).toHaveText("Krok 1 · 30 min");
  const timerBox = (await timer.boundingBox())!;
  const fabBox = (await fab.boundingBox())!;
  expect(timerBox.width).toBeGreaterThan(330);
  expect(fabBox.y + fabBox.height).toBeLessThanOrEqual(timerBox.y);
  await page.screenshot({ path: "test-results/przepis-minutnik.png" });
  await page.getByRole("button", { name: "Zamknij minutnik" }).click();
  await server.put("/api/pantry", { data: { names: [] } });
});

test("nowy przepis i edycja: szkic wraca po zmianie zakładki, znika po zapisaniu", async ({ page }) => {
  const dialogs: string[] = [];
  page.on("dialog", (dialog) => {
    dialogs.push(dialog.message());
    return dialog.dismiss();
  });
  await login(page);
  await page.locator(".tabbar").getByRole("link", { name: "Dodaj" }).click();
  await page.getByRole("link", { name: /Ręcznie/ }).click();
  await page.getByRole("textbox", { name: "Nazwa" }).fill("Pierogi ruskie");
  await page.getByPlaceholder("np. 200 g mąki").first().fill("500 g mąki");

  // Podpowiedzi: jedno zdanie, reszta pod „?”
  const hint = page.locator("details.form-hint").first();
  await expect(hint.locator("p")).toBeHidden();
  await hint.locator("summary").click();
  await expect(hint.locator("p")).toBeVisible();

  // Inna zakładka i powrót - wpisane dane są na miejscu
  await page.locator(".tabbar").getByRole("link", { name: "Przepisy" }).click();
  await expect(page.getByRole("heading", { name: "Przepisy" })).toBeVisible();
  await page.locator(".tabbar").getByRole("link", { name: "Dodaj" }).click();
  await page.getByRole("link", { name: /Ręcznie/ }).click();
  await expect(page.getByRole("textbox", { name: "Nazwa" })).toHaveValue("Pierogi ruskie");
  await expect(page.getByPlaceholder("np. 200 g mąki").first()).toHaveValue("500 g mąki");
  await expect(page.getByText("Przywrócono szkic")).toBeVisible();
  await page.screenshot({ path: "test-results/szkic.png" });

  // „Wyczyść” zaczyna od nowa
  await page.getByRole("button", { name: "Wyczyść" }).click();
  await expect(page.getByRole("textbox", { name: "Nazwa" })).toHaveValue("");
  await expect(page.getByText("Przywrócono szkic")).toHaveCount(0);

  // Po zapisaniu szkic znika
  await page.getByRole("textbox", { name: "Nazwa" }).fill("Pierogi ruskie");
  await page.getByRole("button", { name: "Zapisz" }).click();
  await expect(page.getByRole("heading", { name: "Pierogi ruskie" })).toBeVisible();
  await page.goto("/nowy");
  await expect(page.getByRole("textbox", { name: "Nazwa" })).toHaveValue("");
  await expect(page.getByText("Przywrócono szkic")).toHaveCount(0);

  // Edycja: osobny szkic dla każdego przepisu
  const { id } = await addRecipe("Kopytka", ["1 kg ziemniaków"], ["Ugotuj."]);
  await page.goto(`/przepis/${id}/edytuj`);
  await page.getByRole("textbox", { name: "Nazwa" }).fill("Kopytka z masłem");
  await page.locator(".tabbar").getByRole("link", { name: "Zakupy" }).click();
  await page.goto(`/przepis/${id}/edytuj`);
  await expect(page.getByRole("textbox", { name: "Nazwa" })).toHaveValue("Kopytka z masłem");
  await page.getByRole("button", { name: "Wyczyść" }).click();
  await expect(page.getByRole("textbox", { name: "Nazwa" })).toHaveValue("Kopytka");
  // Bez okien z pytaniami
  expect(dialogs).toEqual([]);
});

test("dodaj: zrozumiały błąd importu, wyłączony „Importuj” wyraźnie nieaktywny", async ({ page }) => {
  await login(page);
  await page.goto("/dodaj");
  const importButton = page.getByRole("button", { name: "Importuj" });
  await expect(importButton).toBeDisabled();
  // Wyłączony: szary, bez gradientu - nie wygląda jak aktywny (we wszystkich efektach)
  const look = (el: HTMLElement) => {
    const s = getComputedStyle(el);
    return { image: s.backgroundImage, background: s.backgroundColor, color: s.color };
  };
  const off = await importButton.evaluate(look);
  expect(off.image).toBe("none");
  for (const fx of ["off", "bold"]) {
    await page.evaluate((v) => document.documentElement.setAttribute("data-fx", v), fx);
    expect((await importButton.evaluate(look)).image).toBe("none");
  }
  await page.evaluate(() => document.documentElement.removeAttribute("data-fx"));
  await page.getByPlaceholder("https://… albo tekst przepisu").fill("https://nie-ma-takiej-strony.invalid/przepis");
  await expect(importButton).toBeEnabled();
  expect(await importButton.evaluate(look)).not.toEqual(off);

  // Błąd połączenia po ludzku, bez nazwy wyjątku (np. „ProxyError”)
  await importButton.click();
  const job = page.locator(".jobs li", { hasText: "nie-ma-takiej-strony.invalid" });
  await expect(job.locator(".error")).toHaveText("Strona nie odpowiada – spróbuj później.", { timeout: 25_000 });
  await page.screenshot({ path: "test-results/dodaj-blad.png" });
});

test("przed zalogowaniem aplikacja nie pyta o plan (bez 401)", async ({ page }) => {
  const planRequests: string[] = [];
  page.on("request", (r) => {
    if (r.url().includes("/api/plan")) planRequests.push(r.url());
  });
  await page.goto("/");
  await expect(page.getByPlaceholder("Hasło")).toBeVisible();
  await page.waitForLoadState("networkidle");
  expect(planRequests).toEqual([]);
  await page.getByPlaceholder("Hasło").fill("test");
  await page.getByRole("button", { name: "Zaloguj" }).click();
  // Po zalogowaniu przepisy z planu trafiają do pamięci telefonu
  await expect.poll(() => planRequests.length).toBeGreaterThan(0);
});

test("logowanie: brak połączenia i awaria serwera to nie „Zła nazwa albo hasło”", async ({ page, context }) => {
  await page.goto("/");
  const password = page.getByPlaceholder("Hasło");
  const submit = page.getByRole("button", { name: "Zaloguj" });
  const error = page.locator(".login .error");
  await password.fill("test");
  await context.setOffline(true);
  await submit.click();
  await expect(error).toHaveText("Brak połączenia. Sprawdź internet i to, czy Tailscale jest włączony.");
  await context.setOffline(false);
  // Serwer działa, ale zwraca błąd
  await page.route("**/api/auth/login", (route) => route.fulfill({ status: 500, body: "Internal Server Error" }), { times: 1 });
  await submit.click();
  await expect(error).toHaveText("Serwer zgłosił błąd (500). Spróbuj za chwilę.");
  await password.fill("zle-haslo");
  await submit.click();
  await expect(error).toHaveText("Zła nazwa albo hasło");
  await password.fill("test");
  await submit.click();
  await expect(page.getByRole("heading", { name: "Przepisy" })).toBeVisible();
});

test("czat: stuknięcie w pole chowa pasek zakładek, pole siedzi na dole (klawiatura iPhone)", async ({ page }) => {
  await page.route("**/api/auth/status", async (route) => {
    const response = await route.fetch();
    route.fulfill({ response, json: { ...(await response.json()), ai_enabled: true } });
  });
  // Długa rozmowa - po stuknięciu w pole ma być widać jej koniec
  await page.route("**/api/chat", (route) =>
    route.fulfill({ json: { text: "Pomysł.\n\n".repeat(30) + "Ostatnia odpowiedź", new_recipe: null, recipes: [] } }),
  );
  await login(page);
  await page.getByRole("link", { name: "Czat" }).click();
  await page.getByLabel("Wiadomość").fill("Coś na obiad");
  await page.getByRole("button", { name: "Wyślij" }).click();
  await expect(page.getByText("Ostatnia odpowiedź")).toBeVisible();
  await page.getByLabel("Wiadomość").blur();
  await page.evaluate(() => window.scrollTo(0, 0));
  const html = page.locator("html");
  await expect(html).not.toHaveClass(/kb-open/);
  await expect(page.locator(".tabbar")).toBeVisible();
  // W aplikacji z ekranu głównego wysokości okna się nie różnią - liczy się samo stuknięcie w pole
  await page.getByLabel("Wiadomość").tap();
  await expect(html).toHaveClass(/kb-open/);
  // Widać ostatnią wiadomość, nie początek rozmowy
  await expect(page.getByText("Ostatnia odpowiedź")).toBeInViewport();
  await expect(page.locator(".tabbar")).toBeHidden();
  const input = (await page.locator(".chat-input").boundingBox())!;
  const height = await page.evaluate(() => window.visualViewport!.height);
  expect(Math.abs(input.y + input.height - height)).toBeLessThan(2);
  await page.getByLabel("Wiadomość").blur();
  await expect(html).not.toHaveClass(/kb-open/);
  await expect(page.locator(".tabbar")).toBeVisible();
});

test("porządki: długie napisy w przyciskach zawijają się, nie wyjeżdżają poza ramkę", async ({ page }) => {
  await page.route("**/api/auth/status", async (route) => {
    const response = await route.fetch();
    route.fulfill({ response, json: { ...(await response.json()), ai_enabled: true } });
  });
  await page.route("**/api/recipes/image-search", (route) =>
    route.fulfill({ json: { running: false, done: 0, found: 0, total: 0, missing: 12 } }),
  );
  await login(page);
  await page.goto("/ustawienia/porzadki");
  const buttons = page.locator("section.box .wide");
  await expect(page.getByRole("link", { name: /Podziel przepisy na sekcje/ })).toBeVisible();
  await expect(page.getByRole("button", { name: /Znajdź zdjęcia w internecie \(12 bez zdjęcia\)/ })).toBeVisible();
  // Tekst ma się mieścić w polu treści przycisku (bez paddingu), a nie tylko w jego ramce
  const overflowing = await buttons.evaluateAll((els) =>
    els
      .filter((el) => {
        const box = el.getBoundingClientRect();
        const css = getComputedStyle(el);
        const left = box.left + parseFloat(css.borderLeftWidth) + parseFloat(css.paddingLeft);
        const right = box.right - parseFloat(css.borderRightWidth) - parseFloat(css.paddingRight);
        const range = document.createRange();
        range.selectNodeContents(el);
        const text = range.getBoundingClientRect();
        return text.left < left - 1 || text.right > right + 1;
      })
      .map((el) => el.textContent),
  );
  expect(overflowing).toEqual([]);
  await page.screenshot({ path: "test-results/porzadki-przyciski.png" });
});

test("porządki: rozmazane zdjęcia bez większej wersji - lista z wyborem podobnego zdjęcia", async ({ page }) => {
  const pixel = "data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='40' height='30'><rect width='40' height='30' fill='%23c84'/></svg>";
  let status = {
    running: false,
    done: 0,
    improved: 0,
    total: 0,
    low_res: 2,
    unchecked: 0,
    left: [
      { id: 101, title: "Pierogi ruskie z cebulką i bardzo długim tytułem, który musi się zawinąć", thumb_url: null },
      { id: 102, title: "Zupa krem z dyni", thumb_url: null },
    ],
  };
  let upgradeStarted = false;
  await page.route("**/api/recipes/image-upgrade", (route) => {
    if (route.request().method() === "POST") upgradeStarted = true;
    route.fulfill({ json: status });
  });
  await page.route("**/api/recipes/*/image-candidates", (route) => route.fulfill({ json: [pixel, pixel + "#2"] }));
  await page.route("**/api/recipes/102/keep-image", (route) => {
    status = { ...status, low_res: status.low_res - 1, left: status.left.filter((r) => r.id !== 102) };
    route.fulfill({ json: status });
  });
  await login(page);
  await page.goto("/ustawienia/porzadki");

  // Wszystko już sprawdzone: zamiast przycisku, który powtarzałby to samo, jest lista przepisów
  await expect(page.getByText(/Rozmazane zdjęcia \(2\)/)).toBeVisible();
  await expect(page.getByRole("button", { name: /Popraw rozmazane zdjęcia/ })).toHaveCount(0);
  const row = page.getByRole("button", { name: /Pierogi ruskie/ });
  // Długi tytuł zawija się: wiersz mieści się w karcie i tekst nie wychodzi poza wiersz
  const fits = await row.evaluate((el) => {
    const card = el.closest("section.box")!.getBoundingClientRect();
    const box = el.getBoundingClientRect();
    return el.scrollWidth <= el.clientWidth + 1 && box.left >= card.left - 1 && box.right <= card.right + 1;
  });
  expect(fits).toBe(true);

  // Stuknięcie w przepis pokazuje podobne zdjęcia z internetu do wyboru
  await row.click();
  await expect(page.locator(".low-res-list .candidates img")).toHaveCount(2);
  await expect(page.getByRole("button", { name: /Pokaż inne/ })).toBeVisible();
  await page.screenshot({ path: "test-results/porzadki-rozmazane-lista.png" });

  // Wybór zdjęcia zapisuje je raz (podwójne stuknięcie nie wysyła drugiego) i przepis znika z listy
  let saves = 0;
  await page.route("**/api/recipes/101/image-from-url", async (route) => {
    saves += 1;
    await new Promise((r) => setTimeout(r, 300));
    status = { ...status, low_res: status.low_res - 1, left: status.left.filter((r) => r.id !== 101) };
    route.fulfill({ json: { id: 101, title: "Pierogi ruskie" } });
  });
  await page.locator(".low-res-list .candidates button").first().dblclick();
  await expect(page.getByRole("button", { name: /Pierogi ruskie/ })).toHaveCount(0);
  expect(saves).toBe(1);

  // „Zostaw obecne zdjęcie” chowa drugi przepis z listy, a po nim wraca zwykły przycisk
  await page.getByRole("button", { name: /Zupa krem z dyni/ }).click();
  await page.getByRole("button", { name: "Zostaw obecne zdjęcie" }).click();
  await expect(page.getByRole("button", { name: /Zupa krem z dyni/ })).toHaveCount(0);
  await expect(page.getByRole("button", { name: /Popraw rozmazane zdjęcia \(0\)/ })).toBeDisabled();
  expect(upgradeStarted).toBe(false);
});

test("statystyki korzystania: wiersz w Konto i domownicy otwiera panel z okresem", async ({ page }) => {
  await login(page);
  // Ekran, z którego idzie zapytanie, trafia do statystyk (nagłówek X-Ekran)
  const screen = page.waitForRequest((r) => r.url().includes("/api/") && r.headers()["x-ekran"] === "zakupy");
  await page.goto("/zakupy");
  await screen;
  await page.goto("/ustawienia/konto");
  await page.getByRole("button", { name: /Statystyki korzystania/ }).click();
  const owner = page.getByRole("region", { name: /Statystyki: / }).first();
  await expect(owner).toBeVisible();
  await expect(owner.getByText("zapytania AI")).toBeVisible();
  await expect(page.getByText(/Najczęściej używa: .*Zakupy/).first()).toBeVisible();
  await expect(page.getByRole("button", { name: "30 dni" })).toHaveAttribute("aria-pressed", "true");
  const week = page.waitForRequest((r) => r.url().includes("/api/stats?days=7"));
  await page.getByRole("button", { name: "7 dni" }).click();
  await week;
  await expect(page.getByRole("button", { name: "7 dni" })).toHaveAttribute("aria-pressed", "true");
  if (process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/statystyki.png` });
});

test("kalendarz: „zmień adres” daje nowy adres, a stary przestaje działać", async ({ page, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await login(page);
  const before = ((await (await server.get("/api/calendar/link")).json()) as { path: string }).path;
  await page.goto("/ustawienia/informacje");
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "zmień adres" }).click();
  await expect(page.getByText("Nowy adres skopiowany")).toBeVisible();
  const after = ((await (await server.get("/api/calendar/link")).json()) as { path: string }).path;
  expect(after).not.toBe(before);
  expect((await server.get(before)).status()).toBe(404);
  expect((await server.get(after)).status()).toBe(200);
});

test("tryb gotowania: panel „Jak wyszło?” jest nad ekranem gotowania i minutnikiem", async ({ page }) => {
  const { id } = await addRecipe("Placki z marchewki", ["500 g marchewki"], ["Smaż placki 3 min."]);
  await login(page);
  await page.goto(`/przepis/${id}/gotuj`);
  await page.getByRole("button", { name: "Zaczynamy ›" }).click();
  await page.getByRole("button", { name: "⏱ Minutnik 3 min" }).click();
  await expect(page.locator(".timers")).toBeVisible();
  const done = page.getByRole("button", { name: "✅ Ugotowane" });
  await done.click();
  const sheet = page.getByRole("dialog", { name: "Jak wyszło?" });
  // click() pada, gdy coś zasłania przycisk (trial = samo sprawdzenie); pasek minutnika byłby na wysokości zdjęcia
  await sheet.getByRole("button", { name: "📷 Dodaj zdjęcie" }).click({ trial: true });
  // Stuknięcie obok panelu tylko go zamyka - zostajemy na tym samym kroku
  await page.touchscreen.tap(195, 40);
  await expect(sheet).toHaveCount(0);
  await expect(page.getByText("Krok 1 z 1")).toBeVisible();
  await done.click();
  await sheet.locator(".stars button").nth(4).click();
  await sheet.getByPlaceholder("Notatka na następny raz").fill("więcej masła");
  // W trybie gotowania nie ma paska zakładek, więc panel sięga do dołu ekranu
  const box = (await sheet.boundingBox())!;
  expect(Math.round(box.y + box.height)).toBe(await page.evaluate(() => window.innerHeight));
  await sheet.getByRole("button", { name: "✅ Zapisz" }).click();
  await expect(page.getByRole("status")).toContainText("Smacznego");
  await expect(page.locator(".cooking")).toHaveCount(0);
  // Najnowszy wpis w dzienniku
  const { cook_log } = (await (await server.get(`/api/recipes/${id}`)).json()) as { cook_log: object[] };
  expect(cook_log[0]).toMatchObject({ rating: 5, note: "więcej masła" });
  await page.getByRole("button", { name: "Zamknij minutnik" }).click();
});

test("tryb gotowania: podwójne stuknięcie „Ugotowane” nie zapisuje pustego wpisu", async ({ page }) => {
  const { id } = await addRecipe("Placki z marchewki", ["500 g marchewki"], ["Smaż placki 3 min."]);
  let saves = 0;
  page.on("request", (r) => {
    if (r.url().endsWith("/cooked")) saves++;
  });
  await login(page);
  await page.goto(`/przepis/${id}/gotuj`);
  await page.getByRole("button", { name: "Zaczynamy ›" }).click();
  const box = (await page.getByRole("button", { name: "✅ Ugotowane" }).boundingBox())!;
  const x = box.x + box.width / 2;
  const y = box.y + box.height / 2;
  await page.touchscreen.tap(x, y);
  await page.waitForTimeout(250);
  await page.touchscreen.tap(x, y);
  // Panel jest otwarty, a jego „Zapisz” leży dokładnie w tym miejscu - i zaczyna działać dopiero po chwili
  const save = page.getByRole("button", { name: "✅ Zapisz" });
  await save.click({ trial: true });
  const at = (await save.boundingBox())!;
  expect(y).toBeGreaterThan(at.y);
  expect(y).toBeLessThan(at.y + at.height);
  expect(saves).toBe(0);
  await page.touchscreen.tap(x, y);
  await expect(page.getByRole("status")).toContainText("Smacznego");
  expect(saves).toBe(1);
});

// Czat z włączonym na niby AI i zapisaną rozmową: 20 pytań i 20 odpowiedzi
async function openLongChat(page: Page) {
  await page.route("**/api/auth/status", async (route) => {
    const response = await route.fetch();
    route.fulfill({ response, json: { ...(await response.json()), ai_enabled: true } });
  });
  await login(page);
  await page.evaluate(() => {
    const talk = Array.from({ length: 20 }, (_, i) => [
      { role: "user", text: `Pytanie ${i + 1}` },
      { role: "assistant", text: `Odpowiedź ${i + 1}` },
    ]);
    localStorage.setItem("chat-messages", JSON.stringify(talk.flat()));
  });
  await page.goto("/czat");
  await expect(page.getByText("Odpowiedź 20")).toBeVisible();
}

test("czat: 21. pytanie w tej samej rozmowie też dostaje odpowiedź", async ({ page }) => {
  await openLongChat(page);
  let sent: { text: string }[] = [];
  await page.route("**/api/chat", async (route) => {
    // Prawdziwy serwer sprawdza rozmowę: za długą odrzuca (422), inaczej mówi tylko, że nie ma klucza AI (502)
    const response = await route.fetch();
    if (response.status() !== 502) return route.fulfill({ response });
    sent = route.request().postDataJSON().messages;
    return route.fulfill({ json: { text: "Placki z cukinii", new_recipe: null, recipes: [] } });
  });
  await page.getByLabel("Wiadomość").fill("Pytanie 21");
  await page.getByRole("button", { name: "Wyślij" }).click();
  await expect(page.getByText("Placki z cukinii")).toBeVisible();
  // Do AI idzie koniec rozmowy, a na ekranie zostaje cała
  expect(sent.at(-1)!.text).toBe("Pytanie 21");
  expect(sent.at(-2)!.text).toBe("Odpowiedź 20");
  await expect(page.locator(".bubble")).toHaveCount(42);
  await expect(page.locator(".bubble").first()).toHaveText("Pytanie 1");
});

test("czat: z otwartą klawiaturą koniec rozmowy i błąd widać nad polem wpisywania", async ({ page }) => {
  await openLongChat(page);
  await page.route("**/api/chat", (route) => route.fulfill({ status: 502, json: { detail: "AI jest zajęte" } }));
  // Ile px nad polem wpisywania kończy się element (ujemne = schowany pod polem)
  const above = (selector: string) =>
    page.evaluate((s) => {
      const bottom = [...document.querySelectorAll(s)].at(-1)?.getBoundingClientRect().bottom ?? Infinity;
      return document.querySelector(".chat-input")!.getBoundingClientRect().top - bottom;
    }, selector);
  await page.getByLabel("Wiadomość").tap();
  await expect(page.locator("html")).toHaveClass(/kb-open/);
  await expect.poll(() => above(".bubble")).toBeGreaterThanOrEqual(0);
  // Pytanie wysłane od razu, gdy klawiatura jeszcze się wysuwa
  await page.getByLabel("Wiadomość").fill("Pytanie 21");
  await page.keyboard.press("Enter");
  await expect(page.locator(".chat .error")).toContainText("AI jest zajęte");
  await expect.poll(() => above(".chat .error")).toBeGreaterThanOrEqual(0);
});

test("ugotowane: zużyte produkty z „W domu” znikają po zapisaniu (z możliwością odznaczenia)", async ({ page }) => {
  const ingredients = [{ text: "1 kg karkówki", name: "karkówka" }, { text: "2 cebule", name: "cebula" }, { text: "sól i pieprz", name: "sól i pieprz" }];
  let found = (await (await server.get("/api/recipes", { params: { q: "Karkówka z cebulą" } })).json()) as { id: number }[];
  if (!found.length) {
    await server.post("/api/recipes", { data: { title: "Karkówka z cebulą", ingredients, steps: [{ text: "Piecz." }] } });
    found = (await (await server.get("/api/recipes", { params: { q: "Karkówka z cebulą" } })).json()) as { id: number }[];
  }
  await server.put("/api/pantry", { data: { names: ["karkówka", "cebula", "mleko"] } });
  await login(page);
  await page.goto(`/przepis/${found[0].id}`);
  await expect(page.getByRole("button", { name: "✅ Ugotowane" })).toBeVisible();
  // Przepis z pamięci telefonu widać od razu, a świeży z serwera przychodzi przy otwartym panelu
  const { late, release } = slowNetwork();
  await page.route(`**/api/recipes/${found[0].id}`, async (route) => {
    await late;
    await route.continue();
  });
  await page.reload();
  await page.getByRole("button", { name: "✅ Ugotowane" }).click();
  const sheet = page.getByRole("dialog", { name: "Jak wyszło?" });
  await sheet.getByText("Zużyte z „W domu” (2/2)").click();
  await page.screenshot({ path: "test-results/ugotowane-zuzyte.png" });
  // Cebula jednak została - odznaczamy
  await sheet.getByLabel("cebula").uncheck();
  await expect(sheet.getByText("Zużyte z „W domu” (1/2)")).toBeVisible();
  const fresh = page.waitForResponse(`**/api/recipes/${found[0].id}`);
  release();
  await fresh;
  await page.waitForTimeout(300);
  await expect(sheet.getByText("Zużyte z „W domu” (1/2)")).toBeVisible();
  await sheet.getByRole("button", { name: "✅ Zapisz" }).click();
  await expect(page.getByRole("status")).toContainText("Z „W domu” znika: karkówka");
  await expect
    .poll(async () => (await (await server.get("/api/pantry")).json()) as string[], { timeout: 15_000 })
    .toEqual(expect.arrayContaining(["cebula", "mleko"]));
  await expect.poll(async () => ((await (await server.get("/api/pantry")).json()) as string[]).includes("karkówka"), { timeout: 15_000 }).toBe(false);
});

test("zakupy: kilka pozycji naraz po przecinkach albo wklejonych w liniach", async ({ page }) => {
  await server.post("/api/shopping/clear", { params: { only_checked: "false" } });
  await server.post("/api/shopping", { data: { text: "chleb" } });
  await login(page);
  await page.getByRole("link", { name: "Zakupy" }).click();
  const input = page.getByPlaceholder("Dopisz, np. papier do pieczenia");
  await input.fill("mleko 3,2%, chleb, masło");
  await expect(page.getByText("Dodam 2 pozycje: mleko 3,2%, masło (już są: chleb)")).toBeVisible();
  await page.screenshot({ path: "test-results/zakupy-kilka-pozycji.png" });
  await page.getByRole("button", { name: "Dodaj", exact: true }).click();
  await expect(page.getByRole("status")).toContainText("Dodano 2 pozycje. Już były: chleb.");
  await expect(page.locator(".checklist .item-text")).toHaveCount(3);
  await expect
    .poll(async () => ((await (await server.get("/api/shopping")).json()) as { text: string }[]).map((i) => i.text).sort())
    .toEqual(["chleb", "masło", "mleko 3,2%"]);
  // Wklejona lista w liniach zamienia się na przecinki
  await input.focus();
  await page.evaluate(() => {
    const data = new DataTransfer();
    data.setData("text/plain", "jajka\npomidory\n");
    document.activeElement!.dispatchEvent(new ClipboardEvent("paste", { clipboardData: data, bubbles: true, cancelable: true }));
  });
  await expect(input).toHaveValue("jajka, pomidory");
});

test("przepisy: filtr „do 30 min” pokazuje tylko szybkie przepisy", async ({ page }) => {
  await addRecipe("Jajecznica szybka", ["3 jajka"], ["Smaż 5 min."], { total_minutes: 10 });
  await addRecipe("Bigos długi", ["1 kg kapusty"], ["Duś 3 h."], { total_minutes: 180 });
  await login(page);
  await page.getByRole("button", { name: /^Filtry/ }).click();
  await page.getByRole("button", { name: "⏱️ do 30 min" }).click();
  await expect(page.locator(".grid .card", { hasText: "Jajecznica szybka" })).toBeVisible();
  await expect(page.locator(".grid .card", { hasText: "Bigos długi" })).toHaveCount(0);
  // Przepis bez podanego czasu też odpada
  await expect(page.locator(".grid .card", { hasText: "Sałatka grecka" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Filtry 1" })).toBeVisible();
  await page.screenshot({ path: "test-results/filtr-30-min.png" });
  await page.getByRole("button", { name: "⏱️ do 30 min" }).click();
  await expect(page.locator(".grid .card", { hasText: "Bigos długi" })).toBeVisible();
});

test("przepis: przelicznik formy (tortownica 24 cm zamiast 26)", async ({ page }) => {
  const { id } = await addRecipe("Sernik w tortownicy", ["1 kg twarogu", "4 jajka"], ["Piecz w tortownicy o średnicy 26 cm przez 60 min."]);
  await login(page);
  await page.goto(`/przepis/${id}`);
  await page.getByRole("button", { name: "4 porcje" }).click();
  const sheet = page.getByRole("dialog", { name: "Przelicz na formę" });
  await expect(sheet.getByPlaceholder("np. 28")).toHaveValue("26");
  // Formularz na całą szerokość panelu, a nie w jednej z trzech kolumn
  expect((await sheet.locator(".pan-form").boundingBox())!.width).toBeGreaterThan(300);
  await sheet.getByPlaceholder("np. 24").fill("24");
  await expect(sheet.getByPlaceholder("drugi bok").first()).toBeVisible();
  await expect(sheet.getByText("Składniki × 0,85")).toBeVisible();
  await page.screenshot({ path: "test-results/przelicznik-formy.png" });
  await sheet.getByRole("button", { name: "Przelicz składniki" }).click();
  await expect(page.getByText("0,85 kg twarogu")).toBeVisible();
  await expect(page.getByRole("button", { name: "⌀ 24 cm (× 0,85)" })).toBeVisible();
  // Powrót do porcji z przepisu
  await page.getByRole("button", { name: "⌀ 24 cm (× 0,85)" }).click();
  await page.getByRole("button", { name: "Wróć do porcji z przepisu" }).click();
  await expect(page.getByText("1 kg twarogu")).toBeVisible();
});
