import { useEffect, useRef, useState } from "react";
import { api, Recipe } from "../../api";
import { clearProgress } from "../../lib/progress";
import { usedFromPantry } from "../../lib/similar";
import { forgetPantry } from "../../lib/usePantry";
import { useToast } from "../../lib/toast";
import AutoTextarea from "../AutoTextarea";
import Sheet from "../Sheet";
import Stars from "../Stars";

// "Ugotowane": wpis w dzienniku gotowania. Ocena, notatka ("za słone") i zdjęcie
// są opcjonalne - samo "Zapisz" działa jak dawny przycisk. Produkty z "W domu" użyte w przepisie
// są zaznaczone do usunięcia (zwinięta lista); zapis usuwa je po kilku sekundach, z "Cofnij".
export default function CookedSheet({ recipe, onSaved, onClose }: { recipe: Recipe; onSaved: (r: Recipe) => void; onClose: () => void }) {
  const [rating, setRating] = useState(0);
  const [note, setNote] = useState("");
  const [photo, setPhoto] = useState<File | null>(null);
  const [saving, setSaving] = useState(false);
  const photoInput = useRef<HTMLInputElement>(null);
  const { toast, undoable, run } = useToast();
  const [used, setUsed] = useState<string[]>([]);
  const [chosen, setChosen] = useState<Set<string>>(new Set());

  useEffect(() => {
    let alive = true;
    api
      .getPantry()
      .then((pantry) => {
        if (!alive) return;
        const names = usedFromPantry(pantry, recipe.ingredients.map((i) => i.name || i.text));
        setUsed(names);
        // Łyżka mąki czy szczypta cukru nie kończy zapasu - takie zostają odznaczone
        setChosen(new Set(names.filter((name) => !onlyPinch(name, recipe))));
      })
      .catch(() => undefined); // bez połączenia - bez listy
    return () => {
      alive = false;
    };
    // Świeży przepis z serwera przychodzi w tle - nie może zaznaczyć od nowa tego, co już odznaczone
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [recipe.id]);

  const toggle = (name: string) =>
    setChosen((current) => {
      const next = new Set(current);
      if (next.has(name)) next.delete(name);
      else next.add(name);
      return next;
    });

  const save = async () => {
    setSaving(true);
    const saved = await run(() => api.markCooked(recipe.id, { rating: rating || null, note, photo }));
    setSaving(false);
    if (saved) {
      clearProgress(recipe.id);
      onSaved(saved);
      const remove = used.filter((name) => chosen.has(name));
      if (remove.length) {
        undoable(`Zapisane! Z „W domu” znika: ${remove.join(", ")} (Cofnij je zostawi)`, () =>
          api.removeFromPantry(remove).then(forgetPantry, () => toast("Nie udało się usunąć z „W domu”")),
        );
      } else {
        toast("Zapisane! Smacznego 🙂");
      }
    }
  };

  // W trybie gotowania „Zapisz” leży tam, gdzie „Ugotowane”: drugie stuknięcie zapisałoby pusty wpis
  return (
    <Sheet title="Jak wyszło?" onClose={onClose} list tapDelay={500}>
      <div className="cooked-form">
        <Stars value={rating || null} onChange={setRating} />
        <AutoTextarea value={note} onChange={(e) => setNote(e.target.value)} rows={2} placeholder="Notatka na następny raz (np. „mniej soli”)" />
        <input ref={photoInput} type="file" accept="image/*" hidden onChange={(e) => setPhoto(e.target.files?.[0] ?? null)} />
        <button type="button" className="sheet-row" onClick={() => photoInput.current?.click()}>
          {photo ? "✅ Zdjęcie dodane (zmień)" : "📷 Dodaj zdjęcie"}
        </button>
        {used.length > 0 && (
          <details className="cooked-used">
            <summary>
              Zużyte z „W domu” ({chosen.size}/{used.length})
            </summary>
            {used.map((name) => (
              <label key={name} className="cooked-used-item">
                <input type="checkbox" checked={chosen.has(name)} onChange={() => toggle(name)} />
                {name}
              </label>
            ))}
          </details>
        )}
        <button type="button" className="primary wide" disabled={saving} onClick={save}>
          {saving ? "Zapisuję…" : "✅ Zapisz"}
        </button>
      </div>
    </Sheet>
  );
}

// Produkt użyty w przepisie tylko w małej ilości (łyżka, łyżeczka, szczypta, do smaku)
const PINCH = /łyż|szczypt|odrobin|do smaku|garść|plaster|ząb/i;
function onlyPinch(name: string, recipe: Recipe): boolean {
  const lines = recipe.ingredients.filter((i) => usedFromPantry([name], [i.name || i.text]).length);
  return lines.length > 0 && lines.every((i) => PINCH.test(i.text));
}
