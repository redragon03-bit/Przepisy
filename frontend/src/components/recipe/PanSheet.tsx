import { useState } from "react";
import { Recipe } from "../../api";
import { findPanSize, formatAmount, panScale } from "../../lib/scale";
import Sheet from "../Sheet";

// Przelicznik formy: "mam tortownicę 24 cm zamiast 28". Okrągła - jedna liczba (średnica),
// prostokątna - dwie (bok × bok). Ilości składników mnożymy przez stosunek pól.
export default function PanSheet({
  recipe,
  onApply,
  onReset,
  onClose,
  active,
}: {
  recipe: Recipe;
  onApply: (scale: number, label: string) => void;
  onReset: () => void;
  onClose: () => void;
  active: boolean;
}) {
  const found = findPanSize([...recipe.ingredients.map((i) => i.text), ...recipe.steps.map((s) => s.text), recipe.description]);
  const [from, setFrom] = useState(found.join(" x "));
  const [to, setTo] = useState("");
  const parse = (text: string) =>
    text
      .split(/[x×*]/)
      .map((n) => Number(n.trim().replace(",", ".")))
      .filter((n) => n > 0)
      .slice(0, 2);
  const scale = panScale(parse(from), parse(to));

  return (
    <Sheet title="Przelicz na formę" onClose={onClose}>
      <div className="pan-form">
        <p className="muted small">Średnica okrągłej formy albo boki prostokątnej (np. 20 x 30), w cm.</p>
        <label>
          Forma w przepisie
          <input inputMode="decimal" value={from} onChange={(e) => setFrom(e.target.value)} placeholder="np. 28" />
        </label>
        <label>
          Twoja forma
          <input inputMode="decimal" value={to} onChange={(e) => setTo(e.target.value)} placeholder="np. 24" />
        </label>
        <p className="pan-result">{scale ? `Składniki × ${formatAmount(scale)}` : "Wpisz oba wymiary"}</p>
        <button type="button" className="primary wide" disabled={!scale} onClick={() => scale && onApply(scale, to.trim())}>
          Przelicz składniki
        </button>
        {active && (
          <button type="button" className="sheet-row" onClick={onReset}>
            Wróć do porcji z przepisu
          </button>
        )}
      </div>
    </Sheet>
  );
}
