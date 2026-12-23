// PLIK WYGENEROWANY - nie zmieniaj ręcznie.
// Źródło: backend/app/schemas.py. Odświeżenie (z folderu backend):
//   python -m app.export_types > ../frontend/src/api-types.ts

export interface AccountIn {
  name: string;
  password: string;
}

// Konto w Ustawieniach → Konta. id None = właściciel.
export interface AccountOut {
  id: number | null;
  name: string;
  is_owner: boolean;
}

// Nowa nazwa albo nowe hasło (puste pola zostają bez zmian).
export interface AccountPatch {
  name?: string | null;
  password?: string | null;
}

// Statystyki jednej osoby; account 0 = właściciel, -1 = aplikacja w tle.
export interface AccountStats {
  account: number;
  name: string;
  active_days: number;
  minutes: number;
  last_seen: string | null;
  recipes_added: number;
  recipes_by_source: StatCount[];
  cooked: number;
  top_cooked: TopRecipe[];
  ai_calls: number;
  ai_failures: number;
  ai_rate_limited: number;
  ai_tokens: number;
  ai_features: StatCount[];
  ai_providers: AiProviderStat[];
  screens: StatCount[];
  shopping_added: number;
  plan_days: number;
}

export interface AiIngredient {
  // Linijka po polsku do wyświetlenia, np. '200 g mąki pszennej'
  text: string;
  // Nazwa kanoniczna do wyszukiwania: po polsku, małymi literami, mianownik liczby pojedynczej, bez ilości i przymiotników typu 'duży', np. 'mąka pszenna', 'pomidor'
  name: string;
  // Ilość jako liczba w jednostce `unit`, null gdy brak
  amount: number | null;
  // g, kg, ml, l, szt., łyżka, łyżeczka, szczypta, ząbek, opakowanie albo ''
  unit: string;
  // Linijka dokładnie tak, jak w źródle
  original_text: string;
  // Część dania, do której należy składnik, np. 'Ciasto', 'Krem', 'Sos'; '' gdy przepis nie ma części
  section?: string;
}

export interface AiProviderStat {
  // Np. "Gemini (klucz 2)", "Groq"
  provider: string;
  // Udane odpowiedzi
  calls: number;
  // Błędy - wtedy aplikacja pytała następne AI
  failures: number;
  // Ile razy AI odpowiedziało: wyczerpany limit (429)
  rate_limited: number;
  tokens_in: number;
  tokens_out: number;
}

export interface AiRecipe {
  title: string;
  // 1-2 zdania o daniu po polsku, albo ''
  description: string;
  // np. '4 porcje', albo ''
  servings: string;
  prep_minutes: number | null;
  cook_minutes: number | null;
  total_minutes: number | null;
  // Kod języka źródła, np. 'pl', 'en'
  original_language: string;
  ingredients: AiIngredient[];
  steps: AiStep[];
  // Numer obrazka ze zdjęciem gotowego dania, albo null
  main_image_index: number | null;
  // 1-4 kategorie, np. ['Danie główne', 'Air fryer']. Wybieraj z listy istniejących kategorii; nową (krótką, z dużej litery) dodaj tylko, gdy żadna nie pasuje
  categories: string[];
  // Szacunkowe kalorie na 1 porcję, null gdy nie da się ocenić
  kcal?: number | null;
  // Szacunkowe białko na 1 porcję w gramach
  protein?: number | null;
  // Szacunkowy tłuszcz na 1 porcję w gramach
  fat?: number | null;
  // Szacunkowe węglowodany na 1 porcję w gramach
  carbs?: number | null;
}

export interface AiStep {
  // Treść kroku po polsku, temperatury w °C
  text: string;
  // Numer obrazka (z listy obrazków) pokazującego ten krok, albo null
  image_index: number | null;
  // Część dania, której dotyczy krok (jak przy składnikach), albo ''
  section?: string;
}

// Skala wyglądu z telefonu (Ustawienia → Wygląd): grupa -> procent, np. {"title": 95}.
export interface AppearanceIn {
  // Procent dla każdej grupy, 50-200
  scales: Record<string, number>;
  // Ekran, np. 'iPhone 428×926 @3'
  device?: string;
}

export interface AppearanceOut {
  // Procent dla każdej grupy, 50-200
  scales: Record<string, number>;
  // Ekran, np. 'iPhone 428×926 @3'
  device: string;
  user: string;
  saved_at: string;
}

export interface AuthStatus {
  authenticated: boolean;
  auth_required: boolean;
  ai_enabled: boolean;
  ai_provider: string | null;
  ai_providers: string[];
  gemini_keys: number;
  ha_enabled: boolean;
  notify_enabled: boolean;
  user_name: string;
  is_owner: boolean;
  user_id: number | null;
}

export interface AutoCategorizeOut {
  // Ilu przepisom AI przypisało kategorie
  updated: number;
  // Ile przepisów nadal nie ma kategorii
  remaining: number;
}

export interface BackupFile {
  name: string;
  size: number;
  created_at: string;
}

export interface CalendarLink {
  path: string;
}

export interface CategoryOut {
  name: string;
  recipe_count: number;
}

export interface ChatIn {
  messages: ChatMessage[];
}

export interface ChatMessage {
  role: "user" | "assistant";
  text: string;
  recipe?: AiRecipe | null;
}

export interface ChatOut {
  text: string;
  recipes: RecipeSummary[];
  new_recipe: AiRecipe | null;
}

export interface ChatSaveIn {
  recipe: AiRecipe;
}

export interface CookLogOut {
  id: number;
  cooked_at: string;
  rating: number | null;
  note: string;
  image_url: string | null;
}

export interface CookMatch {
  recipe: RecipeSummary;
  have: string[];
  missing: string[];
  use_first: string[];
}

export interface CookRequest {
  ingredients: string[];
  max_missing?: number;
}

export interface DifferentIn {
  names: string[];
}

export interface DuplicateGroup {
  // Nazwa, która zostanie (najczęściej używana)
  keep: string;
  // Nazwy do połączenia z `keep`
  others: string[];
  // W ilu przepisach występują wszystkie razem
  recipe_count: number;
  // W ilu przepisach jest każda z nazw
  counts: Record<string, number>;
}

export interface ImageFromUrl {
  url: string;
}

export interface ImageSearchProgress {
  running: boolean;
  done: number;
  found: number;
  total: number;
  missing: number;
}

export interface ImageUpgradeProgress {
  running: boolean;
  done: number;
  improved: number;
  total: number;
  low_res: number;
  unchecked: number;
  left: LowResRecipe[];
}

export interface ImportJobOut {
  id: number;
  kind: "url" | "image" | "text";
  source: string;
  status: "pending" | "running" | "done" | "failed" | "duplicate";
  error: string;
  recipe_id: number | null;
  recipe_count: number;
  created_at: string;
  recipe_title: string;
  recipe_thumb: string;
}

export interface IngredientLineInput {
  // Linijka do wyświetlenia, np. '200 g mąki'
  text: string;
  // Nazwa do wyszukiwania, np. 'mąka pszenna'
  name: string;
  amount?: number | null;
  unit?: string;
  original_text?: string;
  section?: string;
}

export interface IngredientLine {
  // Linijka do wyświetlenia, np. '200 g mąki'
  text: string;
  // Nazwa do wyszukiwania, np. 'mąka pszenna'
  name: string;
  amount: number | null;
  unit: string;
  original_text: string;
  section: string;
}

export interface IngredientOut {
  id: number;
  name: string;
  is_staple: boolean;
  recipe_count: number;
}

export interface IngredientUpdate {
  is_staple: boolean;
}

export interface LoginIn {
  name?: string;
  password: string;
}

export interface LowResRecipe {
  id: number;
  title: string;
  thumb_url: string | null;
}

export interface MealPlanIn {
  day: string;
  recipe_id: number;
}

export interface MealPlanOut {
  id: number;
  day: string;
  recipe: RecipeSummary;
  // Na ile porcji gotujemy; None = jak w przepisie
  servings: number | null;
  // Porcje z przepisu (np. 4), None = nie podano
  base_servings: number | null;
  in_shopping: boolean;
}

export interface MealPlanPatch {
  servings: number;
}

export interface MergeIn {
  keep: string;
  others: string[];
}

export interface MoreImageCandidates {
  skip?: string[];
  round?: number;
}

export interface OwnPasswordIn {
  old_password: string;
  new_password: string;
}

export interface PantryExpiresIn {
  name: string;
  expires: string | null;
}

export interface PantryIn {
  // Wszystkie produkty, które są teraz w domu
  names: string[];
}

export interface PantryItem {
  name: string;
  expires: string | null;
  aisle: string;
  aisle_order: number;
}

export interface PantryNamesIn {
  // Produkty do dopisania albo usunięcia ze spiżarni
  names: string[];
}

export interface PantryRenameIn {
  name: string;
  new_name: string;
}

export interface PlanSuggestionDay {
  day: string;
  recipe: RecipeSummary;
  reason: string;
}

export interface PlanSuggestionIn {
  days: string[];
  // Np. 'raz ryba, do 40 minut'
  wishes?: string;
}

export interface PlanSuggestionOut {
  id: number;
  status: "running" | "done" | "failed";
  error: string;
  text: string;
  days: PlanSuggestionDay[];
}

export interface PrepReminderIn {
  enabled: boolean;
}

export interface PrepReminderOut {
  enabled: boolean;
  available: boolean;
}

export interface PromoHit {
  ingredient: string;
  store: string;
  // Np. 'Lidl 2,49 zł'
  label: string;
}

export interface PromoIdeasIn {
  wishes?: string;
  stores?: string[];
}

export interface PromoIdeasOut {
  id: number;
  status: "running" | "done" | "failed";
  error: string;
  text: string;
  recipes: AiRecipe[];
}

export interface PromoLeafletOut {
  store: string;
  title: string;
  url: string;
  valid_from: string | null;
  valid_to: string | null;
  status: "done" | "failed";
  error: string;
  count: number;
}

export interface PromoRecipe {
  recipe: RecipeSummary;
  promos: PromoHit[];
}

export interface PromoStatus {
  stores: string[];
  running: boolean;
  progress: string;
  last_check: string | null;
  errors: string[];
  leaflets: PromoLeafletOut[];
}

export interface PromotionOut {
  id: number;
  store: string;
  name: string;
  category: string;
  ingredient: string;
  price: string;
  note: string;
  discount: number;
  aisle: string;
  aisle_order: number;
  image_url: string;
  key: string;
  favorite: boolean;
  leaflet: string;
  valid_from: string | null;
  valid_to: string | null;
}

export interface ReceiptApplyIn {
  store?: string;
  items: ReceiptApplyLine[];
}

export interface ReceiptApplyLine {
  raw?: string;
  name: string;
  expires?: string | null;
}

// Produkt odczytany z paragonu, do sprawdzenia przed dodaniem do spiżarni.
export interface ReceiptLineOut {
  raw: string;
  name: string;
  amount: number | null;
  unit: string;
  food: boolean;
  days: number | null;
  known: boolean;
}

export interface ReceiptScanOut {
  id: number;
  status: "running" | "done" | "failed";
  error: string;
  store: string;
  items: ReceiptLineOut[];
}

export interface ReceiptSettingsIn {
  enabled: boolean;
}

export interface ReceiptSettingsOut {
  enabled: boolean;
  used_today: number;
  daily_limit: number;
  ai_enabled: boolean;
}

export interface RecipeIn {
  title: string;
  description?: string;
  servings?: string;
  prep_minutes?: number | null;
  cook_minutes?: number | null;
  total_minutes?: number | null;
  source_url?: string;
  notes?: string;
  ingredients?: IngredientLineInput[];
  steps?: StepIn[];
  categories?: string[];
}

export interface RecipeOut {
  id: number;
  title: string;
  image_url: string | null;
  thumb_url: string | null;
  total_minutes: number | null;
  source_type: "url" | "image" | "text" | "manual" | "ai";
  categories: string[];
  favorite: boolean;
  rating: number | null;
  cooked_count: number;
  last_cooked_at: string | null;
  created_at: string;
  can_edit: boolean;
  image_low_res: boolean;
  description: string;
  servings: string;
  prep_minutes: number | null;
  cook_minutes: number | null;
  source_url: string;
  original_language: string;
  notes: string;
  kcal: number | null;
  protein: number | null;
  fat: number | null;
  carbs: number | null;
  ingredients: IngredientLine[];
  steps: StepOut[];
  step_images: (string | null)[];
  variant_of: VariantRef | null;
  variant_name: string;
  variants: VariantRef[];
  cook_log: CookLogOut[];
}

// Szybka zmiana pojedynczych pól bez wysyłania całego formularza.
export interface RecipePatch {
  favorite?: boolean | null;
  // 0 = usuń ocenę
  rating?: number | null;
  notes?: string | null;
}

export interface RecipeStats {
  // Wszystkie przepisy
  total: number;
  // Przepisy bez kategorii
  uncategorized: number;
}

export interface RecipeSummary {
  id: number;
  title: string;
  image_url: string | null;
  thumb_url: string | null;
  total_minutes: number | null;
  source_type: "url" | "image" | "text" | "manual" | "ai";
  categories: string[];
  favorite: boolean;
  rating: number | null;
  cooked_count: number;
  last_cooked_at: string | null;
  created_at: string;
}

export interface RestoreResult {
  // Ile przepisów jest w przywróconej kopii
  recipes: number;
}

// Składniki i kroki z formularza edycji (także niezapisane) do podziału na sekcje.
export interface SectionsIn {
  title?: string;
  ingredients: string[];
  steps: string[];
}

// Propozycja AI: nowa kolejność (numery z formularza, od 0) i sekcja na każdej pozycji.
// Każdy numer występuje dokładnie raz, więc nic z formularza nie ginie.
export interface SectionsOut {
  ingredient_order: number[];
  ingredient_sections: string[];
  step_order: number[];
  step_sections: string[];
}

export interface ShoppingFromPlan {
  start: string;
  end: string;
  skip_staples?: boolean;
}

export interface ShoppingFromRecipe {
  recipe_id: number;
  factor?: number;
  skip_staples?: boolean;
}

export interface ShoppingItemIn {
  text: string;
}

export interface ShoppingItemOut {
  id: number;
  text: string;
  recipes: string;
  checked: boolean;
  aisle: string;
  aisle_order: number;
  in_ha: boolean;
  promo: string;
  promos: PromoHit[];
}

export interface ShoppingItemPatch {
  checked?: boolean | null;
  text?: string | null;
}

export interface ShoppingResult {
  added: number;
  skipped: string[];
  already: number;
}

export interface StapleIn {
  name: string;
}

// Jedna pozycja statystyk, np. ekran "Czat" i ile razy na nim był(a).
export interface StatCount {
  key: string;
  label: string;
  count: number;
}

export interface StepIn {
  text: string;
  section?: string;
  image?: string | null;
}

export interface StepOut {
  text: string;
  image_url: string | null;
  section: string;
}

export interface SubstituteIn {
  // Linijka składnika, którego brakuje
  ingredient: string;
}

export interface SubstituteOut {
  text: string;
}

export interface TextImportIn {
  // Tekst przepisu
  text: string;
}

export interface TimerIn {
  // Numer minutnika nadany przez telefon
  id: number;
  label: string;
  seconds: number;
}

export interface TopRecipe {
  id: number;
  title: string;
  count: number;
}

export interface UrlImportIn {
  url: string;
  force?: boolean;
}

export interface UsageStats {
  // Okres: 7, 30 albo 0 = całość
  days: number;
  since: string | null;
  // Od kiedy aplikacja liczy czas, ekrany i AI
  tracking_since: string | null;
  accounts: AccountStats[];
}

export interface VariantIn {
  // Np. 'wersja wege', 'na 8 osób'
  wish: string;
}

export interface VariantRef {
  id: number;
  title: string;
  variant_name: string;
}
