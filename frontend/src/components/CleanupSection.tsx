import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api, AuthStatus, DuplicateGroup, ImageSearchProgress, ImageUpgradeProgress, LowResRecipe } from "../api";
import { cachedRecipe, cacheRecipe } from "../lib/recipeCache";
import { useToast } from "../lib/toast";
import ImageCandidates from "./recipe/ImageCandidates";

/** Ustawienia → Porządki (tylko właściciel): kategorie, sekcje, zdjęcia i podwójne składniki. */
export default function CleanupSection({ auth }: { auth: AuthStatus }) {
  const [uncategorized, setUncategorized] = useState(0);
  const [images, setImages] = useState<ImageSearchProgress | null>(null);
  const [upgrade, setUpgrade] = useState<ImageUpgradeProgress | null>(null);
  const [working, setWorking] = useState("");
  const [duplicates, setDuplicates] = useState<DuplicateGroup[] | null>(null);
  const { toast, run } = useToast();

  useEffect(() => {
    api.imageUpgradeStatus().then(setUpgrade, () => undefined);
    if (auth.ai_enabled) {
      api.recipeStats().then((s) => setUncategorized(s.uncategorized), () => undefined);
      api.imageSearchStatus().then(setImages, () => undefined);
    }
  }, [auth.ai_enabled]);

  const autoCategorize = async () => {
    setWorking("categories");
    const result = await run(() => api.autoCategorize());
    setWorking("");
    if (result) {
      setUncategorized(result.remaining);
      toast(result.remaining ? `Przypisano ${result.updated}, zostało ${result.remaining} - stuknij jeszcze raz.` : "Gotowe!");
    }
  };

  const findDuplicates = async () => {
    setWorking("duplicates");
    const found = await run(() => api.findDuplicateIngredients());
    setWorking("");
    if (found) {
      setDuplicates(found);
      if (!found.length) toast("Nie znalazłem podwójnych składników.");
    }
  };

  const merge = async (group: DuplicateGroup, keep: string, others: string[]) => {
    // run() zwraca undefined także po błędzie, więc odpowiedź bez treści zamieniamy na true
    if (await run(() => api.mergeIngredients(keep, others).then(() => true))) {
      setDuplicates((list) => list && list.filter((g) => g !== group));
      toast(`Połączono w „${keep}”.`);
    }
  };

  const skip = async (group: DuplicateGroup) => {
    // Zapisujemy na serwerze - bez tego ta sama para wracała przy każdym wyszukiwaniu
    if (await run(() => api.markIngredientsDifferent([group.keep, ...group.others]).then(() => true))) {
      setDuplicates((list) => list && list.filter((g) => g !== group));
    }
  };

  // Postęp poprawiania zdjęć odświeżamy co kilka sekund, dopóki trwa
  const upgrading = upgrade?.running ?? false;
  useEffect(() => {
    if (!upgrading) return;
    const timer = window.setInterval(() => {
      api.imageUpgradeStatus().then((status) => {
        setUpgrade(status);
        if (!status.running) {
          const rest = status.left.length ? " Dla reszty wybierz podobne zdjęcie z listy." : "";
          toast(status.improved ? `Poprawiono zdjęcia: ${status.improved}.${rest}` : `Nie znalazłem większych wersji.${rest}`);
        }
      }, () => undefined);
    }, 3000);
    return () => window.clearInterval(timer);
  }, [upgrading, toast]);

  const upgradeImages = async () => {
    const status = await run(() => api.startImageUpgrade());
    // Liczniki z poprzedniego przebiegu zerujemy od razu, zanim serwer zacznie nowy
    if (status) setUpgrade({ ...status, running: true, done: 0, total: status.unchecked });
  };

  const findImages = async () => {
    const status = await run(() => api.startImageSearch());
    if (status) {
      setImages(status);
      toast("Szukam zdjęć w tle - postęp widać na liście przepisów.");
    }
  };

  return (
    <section className="box">
      {auth.ai_enabled && (
        <>
          <button type="button" className="wide" disabled={working === "categories" || !uncategorized} onClick={autoCategorize}>
            {working === "categories" ? "AI przypisuje kategorie…" : `✨ Przypisz kategorie (${uncategorized} bez kategorii)`}
          </button>
          <Link className="button wide" to="/sekcje">
            🧩 Podziel przepisy na sekcje (przegląd z AI)
          </Link>
          <button type="button" className="wide" disabled={!images || images.running || !images.missing} onClick={findImages}>
            {images?.running
              ? `🔍 Szukam zdjęć… ${images.done}/${images.total}`
              : `🔍 Znajdź zdjęcia w internecie (${images?.missing ?? 0} bez zdjęcia)`}
          </button>
        </>
      )}
      {/* Gdy wszystkie rozmazane zdjęcia już sprawdziliśmy, przycisk nie powtarza tego samego -
          zostaje sama lista do wyboru podobnego zdjęcia */}
      {(upgrade?.running || !!upgrade?.unchecked || !upgrade?.left.length) && (
        <button type="button" className="wide" disabled={!upgrade || upgrade.running || !upgrade.unchecked} onClick={upgradeImages}>
          {upgrade?.running
            ? `🖼️ Poprawiam zdjęcia… ${upgrade.done}/${upgrade.total}`
            : `🖼️ Popraw rozmazane zdjęcia (${upgrade?.unchecked ?? 0})`}
        </button>
      )}
      {!!upgrade?.unchecked && !upgrade.running && (
        <p className="muted small">
          Najpierw szuka na stronie, z której jest przepis, tego samego zdjęcia w większym rozmiarze. Dla reszty
          pokażę listę, z której wybierzesz podobne zdjęcie z internetu.
        </p>
      )}
      {upgrade && !upgrade.running && upgrade.left.length > 0 && <LowResList left={upgrade.left} onChange={setUpgrade} />}
      <button type="button" className="wide" disabled={working === "duplicates"} onClick={findDuplicates}>
        {working === "duplicates" ? "Szukam…" : "🧹 Znajdź podwójne składniki"}
      </button>
      {duplicates && duplicates.length > 0 && (
        <>
          <p className="muted small">
            Ten sam produkt zapisany inaczej psuje wyszukiwanie i „Co ugotuję?”. Odznacz nazwy, które są innym produktem,
            wybierz nazwę, która zostanie, i stuknij „Połącz”.
          </p>
          {duplicates.map((g) => (
            <DuplicateCard key={[g.keep, ...g.others].join("\n")} group={g} onMerge={(keep, others) => merge(g, keep, others)} onSkip={() => skip(g)} />
          ))}
        </>
      )}
    </section>
  );
}

/** Przepisy z rozmazanym zdjęciem, dla których strona źródłowa nie ma większej wersji.
 *  Stuknięcie w przepis szuka podobnych zdjęć w internecie (jak „Znajdź lepsze” na stronie przepisu). */
function LowResList({ left, onChange }: { left: LowResRecipe[]; onChange: (status: ImageUpgradeProgress) => void }) {
  const [open, setOpen] = useState<number | null>(null);
  const [candidates, setCandidates] = useState<string[] | null>(null);
  const [keeping, setKeeping] = useState(false);
  // Numer ostatniego rozwinięcia: spóźniona odpowiedź starszego wyszukiwania (także dla
  // tego samego przepisu zamkniętego i otwartego ponownie) nie nadpisze nowszej
  const request = useRef(0);
  const { run } = useToast();

  const show = (id: number | null) => {
    request.current += 1;
    setOpen(id);
    setCandidates(null);
    return request.current;
  };

  const toggle = async (id: number) => {
    if (open === id) return void show(null);
    const mine = show(id);
    const found = await run(() => api.imageCandidates(id));
    if (request.current !== mine) return;
    if (!found) return void show(null);
    setCandidates(found);
  };

  const refresh = () => api.imageUpgradeStatus().then(onChange, () => undefined);

  const keep = async (id: number) => {
    setKeeping(true);
    const status = await run(() => api.keepImage(id));
    setKeeping(false);
    if (status) {
      show(null);
      onChange(status);
    }
  };

  return (
    <>
      <p className="muted small">
        🖼️ Rozmazane zdjęcia ({left.length}): nie znalazłem większych wersji. Stuknij przepis, żeby wybrać nowe zdjęcie.
      </p>
      <ul className="low-res-list">
        {left.map((r) => (
          <li key={r.id}>
            <button type="button" className="low-res-row" aria-expanded={open === r.id} onClick={() => toggle(r.id)}>
              {r.thumb_url ? <img src={r.thumb_url} alt="" loading="lazy" /> : <span className="low-res-thumb" />}
              <span className="low-res-title">{r.title}</span>
              <span aria-hidden="true">{open === r.id ? "▾" : "›"}</span>
            </button>
            {open === r.id &&
              (candidates === null ? (
                <p className="muted small">Szukam podobnych zdjęć…</p>
              ) : (
                <>
                  <ImageCandidates
                    key={r.id}
                    recipe={{ id: r.id }}
                    urls={candidates}
                    onPicked={(saved) => {
                      // Stare zdjęcie jest już usunięte z serwera - poprawiamy kopię offline, jeśli jest
                      if (cachedRecipe(saved.id)) cacheRecipe(saved);
                      show(null);
                      refresh();
                    }}
                    onClose={() => show(null)}
                  />
                  <button type="button" className="link small" disabled={keeping} onClick={() => keep(r.id)}>
                    Zostaw obecne zdjęcie
                  </button>
                </>
              ))}
          </li>
        ))}
      </ul>
    </>
  );
}

/** Jedna grupa podobnych nazw: które połączyć i która nazwa zostaje. */
function DuplicateCard({
  group,
  onMerge,
  onSkip,
}: {
  group: DuplicateGroup;
  onMerge: (keep: string, others: string[]) => Promise<void>;
  onSkip: () => Promise<void>;
}) {
  const names = [group.keep, ...group.others];
  // Zapis trwa: oba przyciski zablokowane, żeby nie połączyć i nie oznaczyć jako różne naraz
  const [busy, setBusy] = useState(false);
  const act = async (send: () => Promise<void>) => {
    setBusy(true);
    await send();
    setBusy(false);
  };
  const [picked, setPicked] = useState(() => new Set(names));
  const [keep, setKeep] = useState(group.keep);
  const chosen = names.filter((n) => picked.has(n));
  const target = picked.has(keep) ? keep : chosen[0];
  const toggle = (name: string) =>
    setPicked((old) => {
      const next = new Set(old);
      if (next.has(name)) next.delete(name);
      else next.add(name);
      return next;
    });
  return (
    <div className="duplicate-card">
      <div className="chips">
        {names.map((n) => (
          <button key={n} type="button" className={`chip ${picked.has(n) ? "selected" : ""}`} aria-pressed={picked.has(n)} onClick={() => toggle(n)}>
            {picked.has(n) ? "✓ " : ""}
            {n} <span className="muted small">({group.counts[n] ?? 0})</span>
          </button>
        ))}
      </div>
      {chosen.length >= 2 ? (
        <label className="small">
          Zostaje nazwa
          <select value={target} onChange={(e) => setKeep(e.target.value)}>
            {chosen.map((n) => (
              <option key={n} value={n}>
                {n}
              </option>
            ))}
          </select>
        </label>
      ) : (
        <p className="muted small">Zaznacz co najmniej dwie nazwy tego samego produktu.</p>
      )}
      <div className="duplicate-actions">
        <button
          type="button"
          disabled={busy || chosen.length < 2}
          onClick={() => act(() => onMerge(target, chosen.filter((n) => n !== target)))}
        >
          Połącz {chosen.length >= 2 ? `(${chosen.length})` : ""}
        </button>
        <button type="button" disabled={busy} onClick={() => act(onSkip)}>
          To różne produkty
        </button>
      </div>
    </div>
  );
}
