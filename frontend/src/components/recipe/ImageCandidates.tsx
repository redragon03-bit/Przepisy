import { useRef, useState } from "react";
import { api, Recipe } from "../../api";
import { useToast } from "../../lib/toast";

// Zdjęcia z internetu do wyboru - stuknięcie ustawia zdjęcie przepisu.
// Gdy żadne nie pasuje: "Pokaż inne" szuka kolejnych (bez już pokazanych),
// a "Własne zdjęcie" pozwala wgrać zdjęcie z telefonu.
export default function ImageCandidates({ recipe, urls, onPicked, onClose }: {
  // Wystarczy numer przepisu (używane też w Porządkach, gdzie nie ma całego przepisu)
  recipe: Pick<Recipe, "id">;
  urls: string[];
  onPicked: (r: Recipe) => void;
  onClose: () => void;
}) {
  const { run, toast } = useToast();
  const [shown, setShown] = useState(urls);
  const seen = useRef<string[]>(urls);
  const round = useRef(0);
  const [searching, setSearching] = useState(false);
  // Zapis trwa: blokujemy przyciski, żeby podwójne stuknięcie nie wysłało dwóch zdjęć
  const [saving, setSaving] = useState(false);
  const photoInput = useRef<HTMLInputElement>(null);
  const busy = searching || saving;

  const save = async (send: () => Promise<Recipe>) => {
    if (saving) return;
    setSaving(true);
    const saved = await run(send);
    setSaving(false);
    if (saved) onPicked(saved);
  };

  const pick = (url: string) => save(() => api.setImageFromUrl(recipe.id, url));

  const more = async () => {
    setSearching(true);
    round.current += 1;
    const found = await run(() => api.moreImageCandidates(recipe.id, seen.current, round.current));
    setSearching(false);
    if (!found) return;
    if (!found.length) {
      toast("Nie znalazłem już innych zdjęć - wgraj własne.");
      return;
    }
    seen.current = [...seen.current, ...found];
    setShown(found);
  };

  const upload = (file: File | undefined) => {
    if (file) save(() => api.uploadRecipeImage(recipe.id, file));
  };

  return (
    <section className="box image-candidates">
      {shown.length > 0 ? (
        <>
          <p className="small muted">Stuknij zdjęcie, które pasuje:</p>
          <div className={busy ? "candidates loading" : "candidates"}>
            {shown.map((url) => (
              <button key={url} type="button" disabled={busy} onClick={() => pick(url)}>
                <img src={url} alt="" loading="lazy" referrerPolicy="no-referrer" />
              </button>
            ))}
          </div>
          <p className="small muted">Żadne nie pasuje?</p>
        </>
      ) : (
        <p className="small muted">Nie znalazłem podpowiedzi. Poszukaj innych albo wgraj własne zdjęcie.</p>
      )}
      <div className="candidates-actions">
        <button type="button" className="button small" disabled={busy} onClick={more}>
          {searching ? "Szukam innych…" : "🔄 Pokaż inne"}
        </button>
        <button type="button" className="button small" disabled={busy} onClick={() => photoInput.current?.click()}>
          📷 Własne zdjęcie
        </button>
        <button type="button" className="link small" onClick={onClose}>
          Zamknij
        </button>
      </div>
      <input ref={photoInput} type="file" accept="image/*" hidden onChange={(e) => upload(e.target.files?.[0])} />
    </section>
  );
}
