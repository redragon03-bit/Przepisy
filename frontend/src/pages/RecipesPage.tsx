import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, Category, ImageSearchProgress, RecipeSummary } from "../api";
import IngredientPicker from "../components/IngredientPicker";
import RecipeCard from "../components/RecipeCard";
import ViewIcon from "../components/ViewIcon";
import Sheet from "../components/Sheet";
import { isHidden } from "../lib/hidden";
import { currentRandom, pickRandom } from "../lib/random";
import { recentRecipeIds } from "../lib/recent";
import { listRecipes, storedRecipeList } from "../lib/recipeCache";
import { RECIPE_VIEWS, useRecipeView } from "../lib/recipeView";
import { usePullToRefresh } from "../lib/usePullToRefresh";
import Loading from "../components/Loading";

// Filtry i miejsce przewinięcia trzymamy w pamięci karty przeglądarki, żeby po wejściu
// w przepis i cofnięciu lista wyglądała tak samo jak przed chwilą.
const STORAGE_KEY = "recipes-list";

type Sort = "new" | "rating" | "time" | "az";

const SORTS: { value: Sort; label: string }[] = [
  { value: "new", label: "Najnowsze" },
  { value: "rating", label: "Ocena" },
  { value: "time", label: "Czas" },
  { value: "az", label: "A–Z" },
];

const QUICK_MINUTES = 30;

// Serwer zwraca od najnowszych, resztę sortujemy na telefonie
function sorted(recipes: RecipeSummary[], sort: Sort) {
  const list = [...recipes];
  if (sort === "rating") list.sort((a, b) => (b.rating ?? 0) - (a.rating ?? 0));
  if (sort === "time") list.sort((a, b) => (a.total_minutes ?? Infinity) - (b.total_minutes ?? Infinity));
  if (sort === "az") list.sort((a, b) => a.title.localeCompare(b.title, "pl"));
  return list;
}

type SavedList = {
  q: string;
  ingredients: string[];
  category: string;
  favorites: boolean;
  showFilters: boolean;
  sort: Sort;
  // Tylko przepisy do 30 minut (z podanym czasem)
  quick: boolean;
  scrollY: number;
};

function loadSaved(): SavedList {
  const empty = { q: "", ingredients: [], category: "", favorites: false, showFilters: false, sort: "new" as Sort, quick: false, scrollY: 0 };
  try {
    return { ...empty, ...JSON.parse(sessionStorage.getItem(STORAGE_KEY) ?? "{}") };
  } catch {
    return empty;
  }
}

function save(list: SavedList) {
  try {
    sessionStorage.setItem(STORAGE_KEY, JSON.stringify(list));
  } catch {
    // brak miejsca albo tryb prywatny - trudno, po prostu nie zapamiętamy
  }
}

const MONTH_MS = 30 * 24 * 3600 * 1000;

// Ulubione albo wysoko ocenione przepisy, których nie gotowano od ponad miesiąca (najdawniej pierwsze)
function longNotCooked(recipes: RecipeSummary[]): RecipeSummary[] {
  const now = Date.now();
  const cookedAt = (r: RecipeSummary) => (r.last_cooked_at ? new Date(r.last_cooked_at).getTime() : 0);
  return recipes
    .filter((r) => (r.favorite || (r.rating ?? 0) >= 4) && now - cookedAt(r) > MONTH_MS)
    .sort((a, b) => cookedAt(a) - cookedAt(b))
    .slice(0, 10);
}

// Jeden rząd miniaturek przewijany w bok
function RecipeStrip({ title, recipes }: { title: string; recipes: RecipeSummary[] }) {
  if (!recipes.length) return null;
  return (
    <>
      <p className="muted small recent-title">{title}</p>
      <div className="recent">
        {recipes.map((r) => (
          <Link key={r.id} to={`/przepis/${r.id}`} className="recent-item">
            {r.thumb_url ? <img src={r.thumb_url} alt="" loading="lazy" /> : <div className="card-placeholder">🍽️</div>}
            <span>{r.title}</span>
          </Link>
        ))}
      </div>
    </>
  );
}

// Ostatnio pokazana lista, żeby po powrocie od razu ją narysować (bez "Ładowanie…")
// i móc przewinąć w to samo miejsce, zanim przyjdą świeże dane.
let cache: { recipes: RecipeSummary[]; categories: Category[]; uncategorized: number; total: number } | null = null;

// Rząd kategorii zanika po prawej, gdy dalej są jeszcze chipy do przewinięcia
function markMoreRight(bar: HTMLElement | null) {
  bar?.classList.toggle("more-right", bar.scrollLeft + bar.clientWidth < bar.scrollWidth - 4);
}

// Strona główna: lista przepisów z wyszukiwaniem (nazwa, składniki, opis, kroki, notatki), kategorią i składnikami.
export default function RecipesPage({ aiEnabled }: { aiEnabled: boolean }) {
  const [saved] = useState(loadSaved);
  const [view, setView] = useRecipeView();
  const current = RECIPE_VIEWS.find((v) => v.id === view) ?? RECIPE_VIEWS[2];
  const [viewSheet, setViewSheet] = useState(false);
  const [q, setQ] = useState(saved.q);
  const searchInput = useRef<HTMLInputElement>(null);
  const categoryBar = useRef<HTMLDivElement>(null);
  const [ingredients, setIngredients] = useState<string[]>(saved.ingredients);
  const [category, setCategory] = useState(saved.category);
  const [favorites, setFavorites] = useState(saved.favorites);
  const [categories, setCategories] = useState<Category[]>(cache?.categories ?? []);
  const [uncategorized, setUncategorized] = useState(cache?.uncategorized ?? 0);
  // Po starcie aplikacji (pusta pamięć strony) rysujemy od razu listę zapamiętaną w telefonie,
  // a świeżą z serwera podmieniamy, gdy przyjdzie - zamiast czekać na serwer z pustym ekranem
  const [stored] = useState(() =>
    cache || saved.q || saved.ingredients.length || saved.category || saved.favorites ? null : storedRecipeList(),
  );
  const [total, setTotal] = useState(cache?.total ?? stored?.length ?? 0);
  const [showFilters, setShowFilters] = useState(saved.showFilters);
  const [sort, setSort] = useState<Sort>(saved.sort);
  const [quick, setQuick] = useState(saved.quick);
  const navigate = useNavigate();
  const [recipes, setRecipes] = useState<RecipeSummary[] | null>(cache?.recipes ?? stored);
  const [images, setImages] = useState<ImageSearchProgress | null>(null);

  // Przy wolnej sieci odpowiedź na poprzednie słowo potrafi przyjść po wynikach bieżącego -
  // pokazujemy tylko listę dla filtrów, które są teraz na ekranie
  const filters = JSON.stringify([q, ingredients, category, favorites]);
  const currentFilters = useRef(filters);
  currentFilters.current = filters;
  const loadRecipes = async () => {
    const list = await listRecipes(q, ingredients, category, favorites);
    if (filters === currentFilters.current) setRecipes(list);
  };

  useEffect(() => {
    api.imageSearchStatus().then(setImages);
  }, []);

  useEffect(() => {
    save({ ...loadSaved(), q, ingredients, category, favorites, showFilters, sort, quick });
  }, [q, ingredients, category, favorites, showFilters, sort, quick]);

  useEffect(() => {
    if (recipes) cache = { recipes, categories, uncategorized, total };
  }, [recipes, categories, uncategorized, total]);

  // Po powrocie przewijamy tam, gdzie użytkownik był. Pozycję zapisujemy na bieżąco;
  // nasłuch zdejmujemy w useLayoutEffect, zanim krótsza strona przepisu "zjedzie" w górę.
  // Gdy listy nie ma jeszcze w pamięci (np. iPhone zamknął apkę w tle), przewijamy po pierwszym wczytaniu.
  const restored = useRef(false);
  useLayoutEffect(() => {
    if (restored.current || !recipes) return;
    restored.current = true;
    window.scrollTo(0, saved.scrollY);
  }, [recipes]);

  // Pasek szukania dostaje pełniejsze tło dopiero, gdy przyklei się u góry (lista przewija się
  // pod nim). Wcześniej jest przezroczysty, żeby tło motywu nie urywało się pod nagłówkiem.
  const searchRef = useRef<HTMLDivElement>(null);
  const [searchStuck, setSearchStuck] = useState(false);

  useLayoutEffect(() => {
    const onScroll = () => {
      save({ ...loadSaved(), scrollY: window.scrollY });
      const el = searchRef.current;
      if (el) {
        const stuck = el.getBoundingClientRect().top <= parseFloat(getComputedStyle(el).top) + 1 && window.scrollY > 0;
        setSearchStuck((prev) => (prev === stuck ? prev : stuck));
      }
    };
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  // Zanikanie rzędu kategorii: po każdej zmianie listy i po obrocie ekranu
  useLayoutEffect(() => markMoreRight(categoryBar.current));
  useEffect(() => {
    const onResize = () => markMoreRight(categoryBar.current);
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);

  // W trakcie szukania zdjęć co 3 sekundy sprawdzamy postęp; listę pobieramy od nowa
  // tylko wtedy, gdy przybyło zdjęć (a nie za każdym razem)
  const found = useRef(images?.found ?? 0);
  useEffect(() => {
    if (!images?.running) return;
    const timer = setInterval(async () => {
      const status = await api.imageSearchStatus().catch(() => null);
      if (!status) return;
      setImages(status);
      if (status.found !== found.current || !status.running) {
        found.current = status.found;
        loadRecipes();
      }
    }, 3000);
    return () => clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [images?.running, q, ingredients, category, favorites]);

  const loadCategories = () =>
    Promise.all([
      api.listCategories().then(setCategories),
      api.recipeStats().then((stats) => {
        setUncategorized(stats.uncategorized);
        setTotal(stats.total);
      }),
    ]);
  useEffect(() => {
    loadCategories();
  }, []);

  const { pull, refreshing, ready } = usePullToRefresh(() =>
    Promise.all([loadRecipes(), loadCategories(), api.imageSearchStatus().then(setImages)]),
  );

  useEffect(() => {
    const timer = setTimeout(loadRecipes, 250);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [q, ingredients, category, favorites]);

  // Pokazujemy tylko kategorie, które mają przepisy (plus aktualnie wybraną)
  const visible = categories.filter((c) => c.recipe_count > 0 || c.name === category);

  // Przepis usunięty przed chwilą (można go jeszcze przywrócić "Cofnij") nie pojawia się na liście
  // "Do 30 min" liczymy na telefonie: przepisy bez podanego czasu odpadają
  const visibleRecipes =
    recipes && recipes.filter((r) => !isHidden(r.id) && (!quick || (r.total_minutes != null && r.total_minutes > 0 && r.total_minutes <= QUICK_MINUTES)));
  const shown = visibleRecipes && sorted(visibleRecipes, sort);
  const filtering = Boolean(q || ingredients.length || category || favorites || quick);
  const recent = !filtering && visibleRecipes ? recentRecipeIds().flatMap((id) => visibleRecipes.filter((r) => r.id === id)) : [];
  const forgotten = !filtering && visibleRecipes ? longNotCooked(visibleRecipes) : [];
  const activeFilters = ingredients.length + (sort !== "new" ? 1 : 0) + (quick ? 1 : 0);

  const randomRecipe = () => {
    if (!shown?.length) return;
    const random = pickRandom({ pool: shown.map((r) => r.id), seen: [] });
    navigate(`/przepis/${currentRandom(random)}`, { state: { random } });
  };

  return (
    <>
      {(pull > 0 || refreshing) && (
        <div className="pull-indicator" style={{ height: refreshing ? 40 : pull }}>
          {refreshing ? "Odświeżam…" : ready ? "↻ Puść, aby odświeżyć" : "↓"}
        </div>
      )}
      <header className="topbar">
        <h1>Przepisy</h1>
        <button
          type="button"
          className="head-chip"
          onClick={() => setViewSheet(true)}
          aria-label={`Widok przepisów: ${current.label}`}
        >
          <ViewIcon view={view} />
          Widok
        </button>
        {shown && shown.length > 1 && (
          <button type="button" className="head-chip" onClick={randomRecipe} aria-label="Losuj przepis">
            <span className="head-chip-emoji" aria-hidden="true">🎲</span>
            Losuj
          </button>
        )}
      </header>
      {viewSheet && (
        <Sheet title="Jak pokazać przepisy?" className="sheet-views" onClose={() => setViewSheet(false)}>
          {RECIPE_VIEWS.map((v) => (
            <button
              key={v.id}
              type="button"
              className={`sheet-tile view-tile ${v.id === view ? "active" : ""}`}
              aria-pressed={v.id === view}
              onClick={() => {
                setView(v.id);
                setViewSheet(false);
              }}
            >
              <ViewIcon view={v.id} size={32} />
              <b>{v.label}</b>
              <small>{v.hint}</small>
            </button>
          ))}
        </Sheet>
      )}
      <div ref={searchRef} className={searchStuck ? "search sticky stuck" : "search sticky"}>
        <div className="search-field">
          <input
            ref={searchInput}
            type="search"
            enterKeyHint="search"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && e.currentTarget.blur()}
            placeholder="Szukaj w przepisach…"
          />
          {q && (
            <button
              type="button"
              className="search-clear"
              aria-label="Wyczyść wyszukiwanie"
              // Bez tego pole straciłoby fokus i klawiatura na iPhonie by się schowała
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => {
                setQ("");
                searchInput.current?.focus();
              }}
            >
              ×
            </button>
          )}
        </div>
        <button type="button" className={showFilters || activeFilters ? "active" : ""} onClick={() => setShowFilters(!showFilters)}>
          Filtry{activeFilters ? ` ${activeFilters}` : ""}
        </button>
      </div>
      {recipes !== null && (recipes.length > 0 || category || favorites) && (
        <div className="category-bar" ref={categoryBar} onScroll={(e) => markMoreRight(e.currentTarget)}>
          <button type="button" className={`chip ${category === "" && !favorites ? "selected" : ""}`} onClick={() => { setCategory(""); setFavorites(false); }}>
            Wszystkie <span className="muted">{total}</span>
          </button>
          <button type="button" className={`chip ${favorites ? "selected" : ""}`} onClick={() => setFavorites(!favorites)}>
            ❤️ Ulubione
          </button>
          {visible.map((c) => (
            <button key={c.name} type="button" className={`chip ${category === c.name ? "selected" : ""}`} onClick={() => setCategory(category === c.name ? "" : c.name)}>
              {c.name} <span className="muted">{c.recipe_count}</span>
            </button>
          ))}
          {uncategorized > 0 && (
            <button type="button" className={`chip ${category === "-" ? "selected" : ""}`} onClick={() => setCategory(category === "-" ? "" : "-")}>
              Bez kategorii <span className="muted">{uncategorized}</span>
            </button>
          )}
        </div>
      )}
      {aiEnabled && images?.running && (
        <p className="muted small">
          🔍 Szukam zdjęć… {images.done}/{images.total} (znalezione: {images.found})
        </p>
      )}
      {(showFilters || ingredients.length > 0) && (
        <section className="box">
          {showFilters && (
            <>
              <p className="muted small">Sortuj:</p>
              <div className="chips">
                {SORTS.map((s) => (
                  <button key={s.value} type="button" className={`chip ${sort === s.value ? "selected" : ""}`} onClick={() => setSort(s.value)}>
                    {s.label}
                  </button>
                ))}
              </div>
              <p className="muted small">Czas:</p>
              <div className="chips">
                <button type="button" className={`chip ${quick ? "selected" : ""}`} aria-pressed={quick} onClick={() => setQuick(!quick)}>
                  ⏱️ do {QUICK_MINUTES} min
                </button>
              </div>
            </>
          )}
          <p className="muted small">Przepisy, które mają wszystkie te składniki:</p>
          <IngredientPicker value={ingredients} onChange={setIngredients} />
        </section>
      )}
      <RecipeStrip title="Ostatnio oglądane" recipes={recent} />
      <RecipeStrip title="Dawno nie gotowane" recipes={forgotten} />
      {shown === null ? (
        <Loading />
      ) : shown.length === 0 ? (
        <p className="muted center">
          {filtering ? "Nic nie znaleziono." : "Nie masz jeszcze przepisów. Dodaj pierwszy w zakładce „Dodaj”."}
        </p>
      ) : (
        <div className={`grid view-${view}`}>
          {shown.map((r) => (
            <RecipeCard key={r.id} recipe={r} />
          ))}
        </div>
      )}
    </>
  );
}
