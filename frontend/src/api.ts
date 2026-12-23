// Wszystkie zapytania do backendu w jednym miejscu.
// Typy danych są generowane z backend/app/schemas.py do pliku api-types.ts
// (python -m app.export_types) - tutaj nadajemy im krótsze nazwy używane w aplikacji.
import type * as Api from "./api-types";
import { isProxyError, reportServerProblem } from "./lib/serverStatus";
import { forgetOfflineData, offlineStore } from "./lib/offlineStore";
import { claimPersonal, forgetPersonal, personId } from "./lib/personalData";
import { screenKey } from "./lib/screen";

export type IngredientLine = Api.IngredientLine;
export type RecipeSummary = Api.RecipeSummary;
export type Recipe = Api.RecipeOut;
// Formularz przepisu ma zawsze wszystkie pola (serwer pozwala niektóre pominąć)
export type RecipeInput = Required<Api.RecipeIn>;
export type Category = Api.CategoryOut;
export type Ingredient = Api.IngredientOut;
export type CookMatch = Api.CookMatch;
export type ImportJob = Api.ImportJobOut;
export type AuthStatus = Api.AuthStatus;
export type Appearance = Api.AppearanceOut;
export type Account = Api.AccountOut;
export type ImageSearchProgress = Api.ImageSearchProgress;
export type ImageUpgradeProgress = Api.ImageUpgradeProgress;
export type LowResRecipe = Api.LowResRecipe;
export type ShoppingItem = Api.ShoppingItemOut;
export type PlanEntry = Api.MealPlanOut;
export type AiRecipe = Api.AiRecipe;
export type ChatReply = Api.ChatOut;
export type ShoppingResult = Api.ShoppingResult;
export type BackupFile = Api.BackupFile;
export type CalendarLink = Api.CalendarLink;
export type RecipeStats = Api.RecipeStats;
export type CookLogEntry = Api.CookLogOut;
export type PantryItem = Api.PantryItem;
export type ReceiptScan = Api.ReceiptScanOut;
export type ReceiptLine = Api.ReceiptLineOut;
export type ReceiptSettings = Api.ReceiptSettingsOut;
export type PrepReminder = Api.PrepReminderOut;
export type ReceiptApplyLine = Api.ReceiptApplyLine;
export type PlanSuggestion = Api.PlanSuggestionOut;
export type DuplicateGroup = Api.DuplicateGroup;
export type Promotion = Api.PromotionOut;
export type PromoStatus = Api.PromoStatus;
export type PromoRecipe = Api.PromoRecipe;
export type PromoIdeas = Api.PromoIdeasOut;
export type UsageStats = Api.UsageStats;
export type AccountStats = Api.AccountStats;

export interface ChatMessage extends Api.ChatMessage {
  // Tylko w odpowiedziach asystenta, na ekranie (serwerowi ich nie odsyłamy):
  // polecane przepisy z bazy i numer, pod którym zapisał się przepis wymyślony w tej wiadomości
  recipes?: RecipeSummary[];
  savedId?: number;
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

// Ostatni stan logowania - żeby aplikacja otworzyła się bez internetu (np. lista zakupów w sklepie)
const AUTH_KEY = "auth-status";

export function saveAuth(status: AuthStatus) {
  try {
    localStorage.setItem(AUTH_KEY, JSON.stringify(status));
  } catch {
    // tryb prywatny - bez internetu aplikacja się wtedy nie otworzy, trudno
  }
}

export function savedAuth(): AuthStatus | null {
  try {
    return JSON.parse(localStorage.getItem(AUTH_KEY) ?? "null");
  } catch {
    return null;
  }
}

// Lista zakupów i przepisy zapamiętane offline należą do zalogowanej osoby -
// po wylogowaniu je usuwamy, żeby kolejna osoba na tym telefonie nie zobaczyła cudzych
// Kończy się po usunięciu danych z IndexedDB - dopiero potem wolno przeładować stronę.
function forgetPersonalData(): Promise<void> {
  try {
    forgetPersonal(localStorage, sessionStorage);
  } catch {
    // tryb prywatny - nic nie zapisaliśmy
  }
  return forgetOfflineData();
}

// Po zalogowaniu: dane innej osoby w telefonie (np. po wygaśnięciu jej sesji) usuwamy.
// true = usunięte, trzeba przeładować aplikację, żeby zniknęły też z pamięci ekranów.
export async function claimPersonalData(status: AuthStatus): Promise<boolean> {
  if (!status.authenticated) return false;
  let changed = false;
  try {
    changed = claimPersonal(localStorage, sessionStorage, personId(status), offlineStore);
  } catch {
    return false;
  }
  // Przepisy offline i zapamiętane ekrany w IndexedDB też należą do poprzedniej osoby
  if (changed) await forgetOfflineData();
  return changed;
}

// Wywoływane, gdy serwer odpowie 401 (sesja wygasła) - App.tsx pokazuje wtedy logowanie
let onUnauthorized = () => {};
export function setUnauthorizedHandler(handler: () => void) {
  onUnauthorized = handler;
}

async function request<T>(method: string, path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  const isForm = body instanceof FormData;
  const headers: Record<string, string> = { "X-Ekran": screenKey(window.location.pathname) };
  if (body && !isForm) headers["Content-Type"] = "application/json";
  const send = () =>
    fetch(path, {
      method,
      credentials: "same-origin",
      headers,
      body: isForm ? body : body !== undefined ? JSON.stringify(body) : undefined,
      signal,
    });
  let response: Response;
  try {
    try {
      response = await send();
    } catch (e) {
      // iPhone po powrocie do aplikacji (np. z galerii zdjęć) potrafi raz zgubić połączenie -
      // odczyt (GET) można bezpiecznie powtórzyć, zanim pokażemy błąd
      if (method !== "GET" || signal?.aborted) throw e;
      await new Promise((resolve) => setTimeout(resolve, 400));
      response = await send();
    }
  } catch (e) {
    // Przerwanie przez nas (AbortController) przekazujemy dalej bez zmian
    if (signal?.aborted) throw e;
    // Serwer wyłączony (np. aktualizacja dodatku) albo brak internetu - serverStatus sprawdzi, co to
    reportServerProblem();
    // Safari pisze wtedy "Load failed", Chrome "Failed to fetch" - pokazujemy coś zrozumiałego
    throw new ApiError(0, "Brak połączenia z serwerem - spróbuj jeszcze raz.");
  }
  if (response.status === 401 && path !== "/api/auth/login") onUnauthorized();
  if (!response.ok) {
    let message = `Błąd ${response.status}`;
    let detail: unknown;
    try {
      detail = (await response.json()).detail;
      if (typeof detail === "string") message = detail;
    } catch {
      // odpowiedź bez JSON - zostaje ogólny komunikat
    }
    // 502/503 od Tailscale/HA, gdy dodatek się aktualizuje - pokażemy ekran „Trwa aktualizacja”
    if (isProxyError(response.status, detail)) {
      reportServerProblem();
      message = "Serwer jest chwilowo niedostępny - spróbuj za chwilę.";
    }
    throw new ApiError(response.status, message);
  }
  if (response.status === 204) return undefined as T;
  return response.json();
}

function query(params: Record<string, string | string[]>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    for (const v of Array.isArray(value) ? value : [value]) if (v) search.append(key, v);
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}

export const api = {
  authStatus: () => request<AuthStatus>("GET", "/api/auth/status"),
  // Puste `name` = konto właściciela (jak przed kontami)
  login: (name: string, password: string) => request<void>("POST", "/api/auth/login", { name, password }),
  // Po wylogowaniu przeładowanie: minutniki, czat i zapamiętane ekrany w pamięci aplikacji
  // nie mogą przejść na kolejną osobę
  logout: () =>
    request<void>("POST", "/api/auth/logout")
      .then(() => forgetPersonalData())
      .then(() => window.location.reload()),
  // Konta domowników (Ustawienia → Konta, tylko właściciel)
  listAccounts: () => request<Account[]>("GET", "/api/auth/accounts"),
  // Statystyki korzystania (tylko właściciel); days 0 = całość
  usageStats: (days: number) => request<UsageStats>("GET", `/api/stats?days=${days}`),
  addAccount: (name: string, password: string) => request<Account[]>("POST", "/api/auth/accounts", { name, password }),
  renameOwner: (name: string) => request<Account[]>("PATCH", "/api/auth/accounts/owner", { name }),
  updateAccount: (id: number, data: { name?: string; password?: string }) =>
    request<Account[]>("PATCH", `/api/auth/accounts/${id}`, data),
  deleteAccount: (id: number) => request<Account[]>("DELETE", `/api/auth/accounts/${id}`),
  changePassword: (oldPassword: string, newPassword: string) =>
    request<void>("POST", "/api/auth/password", { old_password: oldPassword, new_password: newPassword }),

  // category: nazwa kategorii, "-" = przepisy bez kategorii, "" = wszystkie
  listRecipes: (q: string, ingredients: string[], category = "", favorite = false) =>
    request<RecipeSummary[]>("GET", `/api/recipes${query({ q, ingredients, category, favorite: favorite ? "true" : "" })}`),
  recipeStats: () => request<RecipeStats>("GET", "/api/recipes/stats"),
  getRecipe: (id: number) => request<Recipe>("GET", `/api/recipes/${id}`),
  createRecipe: (data: RecipeInput) => request<Recipe>("POST", "/api/recipes", data),
  updateRecipe: (id: number, data: RecipeInput) => request<Recipe>("PUT", `/api/recipes/${id}`, data),
  deleteRecipe: (id: number) => request<void>("DELETE", `/api/recipes/${id}`),
  // Ulubione / ocena (0 = usuń) / notatki bez wysyłania całego formularza
  patchRecipe: (id: number, data: { favorite?: boolean; rating?: number; notes?: string }) =>
    request<Recipe>("PATCH", `/api/recipes/${id}`, data),
  imageCandidates: (id: number) => request<string[]>("GET", `/api/recipes/${id}/image-candidates`),
  moreImageCandidates: (id: number, skip: string[], round: number) =>
    request<string[]>("POST", `/api/recipes/${id}/image-candidates`, { skip, round }),
  setImageFromUrl: (id: number, url: string) => request<Recipe>("POST", `/api/recipes/${id}/image-from-url`, { url }),
  imageSearchStatus: () => request<ImageSearchProgress>("GET", "/api/recipes/image-search"),
  startImageSearch: () => request<ImageSearchProgress>("POST", "/api/recipes/image-search"),
  // Rozmazane zdjęcia: większa wersja tego samego zdjęcia ze strony źródłowej
  imageUpgradeStatus: () => request<ImageUpgradeProgress>("GET", "/api/recipes/image-upgrade"),
  startImageUpgrade: () => request<ImageUpgradeProgress>("POST", "/api/recipes/image-upgrade"),
  // „Zostaw obecne”: przepis znika z listy rozmazanych zdjęć (do restartu dodatku)
  keepImage: (id: number) => request<ImageUpgradeProgress>("POST", `/api/recipes/${id}/keep-image`),
  calculateNutrition: (id: number) => request<Recipe>("POST", `/api/recipes/${id}/nutrition`),
  // Wpis w dzienniku gotowania; ocena, notatka i zdjęcie są opcjonalne
  markCooked: (id: number, entry: { rating?: number | null; note?: string; photo?: File | null } = {}) => {
    const form = new FormData();
    if (entry.rating) form.append("rating", String(entry.rating));
    if (entry.note) form.append("note", entry.note);
    if (entry.photo) form.append("photo", entry.photo);
    return request<Recipe>("POST", `/api/recipes/${id}/cooked`, form);
  },
  deleteCooked: (id: number, entryId: number) => request<Recipe>("DELETE", `/api/recipes/${id}/cooked/${entryId}`),
  substitute: (id: number, ingredient: string) =>
    request<{ text: string }>("POST", `/api/recipes/${id}/substitute`, { ingredient }),
  // AI dzieli składniki i kroki z formularza na sekcje (nic nie zapisuje)
  suggestSections: (data: { title: string; ingredients: string[]; steps: string[] }) =>
    request<Api.SectionsOut>("POST", "/api/recipes/sections", data),
  // Przegląd sekcji: przepisy bez sekcji, propozycja AI dla zapisanego przepisu i jej zapis
  sectionsTodo: () => request<RecipeSummary[]>("GET", "/api/recipes/sections/todo"),
  suggestRecipeSections: (id: number) => request<Api.SectionsOut>("POST", `/api/recipes/${id}/sections`),
  applyRecipeSections: (id: number, data: Api.SectionsOut) => request<Recipe>("PUT", `/api/recipes/${id}/sections`, data),
  createVariant: (id: number, wish: string) => request<Recipe>("POST", `/api/recipes/${id}/variant`, { wish }),
  uploadRecipeImage: (id: number, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<Recipe>("POST", `/api/recipes/${id}/image`, form);
  },

  listCategories: () => request<Category[]>("GET", "/api/categories"),
  autoCategorize: () => request<{ updated: number; remaining: number }>("POST", "/api/categories/auto"),

  listIngredients: (q = "", staplesOnly = false) =>
    request<Ingredient[]>("GET", `/api/ingredients${query({ q, staples_only: staplesOnly ? "true" : "" })}`),
  setStaple: (id: number, isStaple: boolean) =>
    request<Ingredient>("PATCH", `/api/ingredients/${id}`, { is_staple: isStaple }),
  // Ten sam produkt zapisany na kilka sposobów ("pomidor", "pomidory") i ich łączenie
  findDuplicateIngredients: () => request<DuplicateGroup[]>("GET", "/api/ingredients/duplicates"),
  mergeIngredients: (keep: string, others: string[]) => request<void>("POST", "/api/ingredients/merge", { keep, others }),
  // „To różne produkty”: serwer zapamiętuje, żeby tych nazw nie proponować już razem
  markIngredientsDifferent: (names: string[]) => request<void>("POST", "/api/ingredients/different", { names }),
  addStaple: (name: string) => request<Ingredient>("POST", "/api/ingredients/staples", { name }),
  whatCanICook: (ingredients: string[], maxMissing: number) =>
    request<CookMatch[]>("POST", "/api/cook", { ingredients, max_missing: maxMissing }),

  listShopping: () => request<ShoppingItem[]>("GET", "/api/shopping"),
  addShoppingItem: (text: string) => request<ShoppingItem>("POST", "/api/shopping", { text }),
  addRecipeToShopping: (recipeId: number, factor = 1) =>
    request<ShoppingResult>("POST", "/api/shopping/from-recipe", { recipe_id: recipeId, factor }),
  addPlanToShopping: (start: string, end: string) =>
    request<ShoppingResult>("POST", "/api/shopping/from-plan", { start, end }),
  setShoppingChecked: (id: number, checked: boolean) =>
    request<ShoppingItem>("PATCH", `/api/shopping/${id}`, { checked }),
  renameShoppingItem: (id: number, text: string) =>
    request<ShoppingItem>("PATCH", `/api/shopping/${id}`, { text }),
  deleteShoppingItem: (id: number) => request<void>("DELETE", `/api/shopping/${id}`),
  clearShopping: (onlyChecked: boolean) =>
    request<void>("POST", `/api/shopping/clear${query({ only_checked: onlyChecked ? "true" : "false" })}`),
  sendShoppingToHa: () => request<ShoppingResult>("POST", "/api/shopping/send-to-ha"),
  // Zmiany z listy w Home Assistant (odhaczenia, nowe pozycje) + cała lista
  syncShopping: () => request<ShoppingItem[]>("POST", "/api/shopping/sync"),

  getPantry: () => request<string[]>("GET", "/api/pantry"),
  setPantry: (names: string[]) => request<string[]>("PUT", "/api/pantry", { names }),
  pantryItems: () => request<PantryItem[]>("GET", "/api/pantry/items"),
  // null = bez terminu
  setPantryExpires: (name: string, expires: string | null) =>
    request<PantryItem[]>("PUT", "/api/pantry/expires", { name, expires }),
  addToPantry: (names: string[]) => request<PantryItem[]>("POST", "/api/pantry/add", { names }),
  removeFromPantry: (names: string[]) => request<PantryItem[]>("POST", "/api/pantry/remove", { names }),
  renamePantryItem: (name: string, newName: string) =>
    request<PantryItem[]>("POST", "/api/pantry/rename", { name, new_name: newName }),

  receiptSettings: () => request<ReceiptSettings>("GET", "/api/receipts/settings"),
  // Przypomnienie o 20:00 o krokach na jutro (namoczyć, zamarynować) - tylko właściciel
  prepReminder: () => request<PrepReminder>("GET", "/api/timers/prep-reminder"),
  setPrepReminder: (enabled: boolean) => request<PrepReminder>("PUT", "/api/timers/prep-reminder", { enabled }),
  setReceiptsEnabled: (enabled: boolean) => request<ReceiptSettings>("PUT", "/api/receipts/settings", { enabled }),
  scanReceipt: (files: File[]) => {
    const form = new FormData();
    for (const file of files) form.append("files", file);
    return request<ReceiptScan>("POST", "/api/receipts", form);
  },
  receiptScan: (id: number) => request<ReceiptScan>("GET", `/api/receipts/${id}`),
  applyReceipt: (store: string, items: ReceiptApplyLine[]) =>
    request<PantryItem[]>("POST", "/api/receipts/apply", { store, items }),

  // Backend nie pamięta rozmowy - wysyłamy jej historię (bez list polecanych przepisów)
  chat: (messages: ChatMessage[], signal?: AbortSignal) =>
    request<ChatReply>(
      "POST",
      "/api/chat",
      { messages: messages.map(({ role, text, recipe }) => ({ role, text, recipe: recipe ?? null })) },
      signal,
    ),
  saveChatRecipe: (recipe: AiRecipe) => request<Recipe>("POST", "/api/chat/save", { recipe }),

  listBackups: () => request<BackupFile[]>("GET", "/api/backups"),
  calendarLink: () => request<CalendarLink>("GET", "/api/calendar/link"),
  resetCalendarLink: () => request<CalendarLink>("POST", "/api/calendar/link/reset"),
  restoreBackup: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<{ recipes: number }>("POST", "/api/backup/restore", form);
  },

  listPlan: (start: string, end: string) => request<PlanEntry[]>("GET", `/api/plan${query({ start, end })}`),
  addToPlan: (day: string, recipeId: number) => request<PlanEntry>("POST", "/api/plan", { day, recipe_id: recipeId }),
  // Na ile porcji gotujemy - przelicza ilości na liście zakupów
  setPlanServings: (id: number, servings: number) => request<PlanEntry>("PATCH", `/api/plan/${id}`, { servings }),
  removeFromPlan: (id: number) => request<void>("DELETE", `/api/plan/${id}`),
  // Plan od AI układa się w tle - wynik odbieramy przez getPlanSuggestion
  suggestPlan: (days: string[], wishes: string) => request<PlanSuggestion>("POST", "/api/plan/suggest", { days, wishes }),
  getPlanSuggestion: (id: number) => request<PlanSuggestion>("GET", `/api/plan/suggest/${id}`),

  // Promocje z gazetek (Lidl, Biedronka, Kaufland...) - serwer sam sprawdza nowe gazetki co 12 godzin
  listPromotions: () => request<Promotion[]>("GET", "/api/promotions"),
  promoStatus: () => request<PromoStatus>("GET", "/api/promotions/status"),
  refreshPromotions: () => request<PromoStatus>("POST", "/api/promotions/refresh"),
  promoRecipes: () => request<PromoRecipe[]>("GET", "/api/promotions/recipes"),
  promoFavorites: () => request<string[]>("GET", "/api/promotions/favorites"),
  setPromoFavorite: (key: string, on: boolean) =>
    request<string[]>(on ? "PUT" : "DELETE", `/api/promotions/favorites/${encodeURIComponent(key)}`),
  promoToShopping: (id: number) => request<ShoppingItem>("POST", `/api/promotions/${id}/shopping`),
  // Pomysły od AI układają się w tle - wynik odbieramy przez getPromoIdeas
  promoIdeas: (wishes: string, stores: string[]) => request<PromoIdeas>("POST", "/api/promotions/ideas", { wishes, stores }),
  getPromoIdeas: (id: number) => request<PromoIdeas>("GET", `/api/promotions/ideas/${id}`),

  // Powiadomienie z Home Assistant o końcu minutnika (gdy ustawiono ha_notify)
  startTimer: (id: number, label: string, seconds: number) => request<void>("POST", "/api/timers", { id, label, seconds }),
  cancelTimer: (id: number) => request<void>("DELETE", `/api/timers/${id}`),
  saveAppearance: (scales: Record<string, number>, device: string) =>
    request<Appearance>("POST", "/api/appearance", { scales, device }),

  // force = importuj, nawet jeśli link już jest w bazie
  importUrl: (url: string, force = false) => request<ImportJob>("POST", "/api/imports/url", { url, force }),
  importText: (text: string) => request<ImportJob>("POST", "/api/imports/text", { text }),
  importImages: (files: File[]) => {
    const form = new FormData();
    files.forEach((file) => form.append("files", file));
    return request<ImportJob>("POST", "/api/imports/images", form);
  },
  listImports: () => request<ImportJob[]>("GET", "/api/imports"),
  getImport: (id: number) => request<ImportJob>("GET", `/api/imports/${id}`),
  retryImport: (id: number) => request<ImportJob>("POST", `/api/imports/${id}/retry`),
  deleteImport: (id: number) => request<void>("DELETE", `/api/imports/${id}`),
};

export function formatMinutes(minutes: number | null): string {
  if (!minutes) return "";
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  return h ? `${h} h${m ? ` ${m} min` : ""}` : `${m} min`;
}

// Data w formacie "2026-10-20" w strefie czasowej telefonu (nie UTC)
export function isoDay(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}
