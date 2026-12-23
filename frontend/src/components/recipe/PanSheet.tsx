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
  // Każda forma: średnica albo pierwszy bok i (dla prostokątnej) drugi bok - osobne pola, bo
  // klawiatura liczbowa iPhone'a nie ma znaku "x"
  const [from, setFrom] = useState([String(found[0] ?? ""), String(found[1] ?? "")]);
  const [to, setTo] = useState(["", ""]);
  const parse = (dims: string[]) => dims.map((n) => Number(n.trim().replace(",", "."))).filter((n) => n > 0);
  const scale = panScale(parse(from), parse(to));
  const label = parse(to).map((n) => formatAmount(n)).join(" × ");

  return (
    <Sheet title="Przelicz na formę" onClose={onClose} list>
      <div className="pan-form">
        <p className="muted small">W cm: średnica okrągłej formy, a przy prostokątnej oba boki.</p>
        <DimsField title="Forma w przepisie" value={from} onChange={setFrom} example="28" />
        <DimsField title="Twoja forma" value={to} onChange={setTo} example="24" />
        <p className="pan-result">{scale ? `Składniki × ${formatAmount(scale)}` : "Wpisz oba wymiary"}</p>
        <button type="button" className="primary wide" disabled={!scale} onClick={() => scale && onApply(scale, label)}>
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

function DimsField({ title, value, onChange, example }: { title: string; value: string[]; onChange: (v: string[]) => void; example: string }) {
  return (
    <fieldset className="pan-dims">
      <legend>{title}</legend>
      <input
        inputMode="decimal"
        value={value[0]}
        onChange={(e) => onChange([e.target.value, value[1]])}
        placeholder={`np. ${example}`}
        aria-label={`${title}: średnica albo bok`}
      />
      <span className="muted">×</span>
      <input
        inputMode="decimal"
        value={value[1]}
        onChange={(e) => onChange([value[0], e.target.value])}
        placeholder="drugi bok"
        aria-label={`${title}: drugi bok (prostokątna)`}
      />
    </fieldset>
  );
}
