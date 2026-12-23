import { FormEvent, useEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { Link } from "react-router-dom";
import { focusEditField } from "../lib/focusField";
import { api, Ingredient, PantryItem } from "../api";
import { afterChanges, sendChanges } from "../lib/offlineShopping";
import { byProduct, findSame } from "../lib/similar";
import { useToast } from "../lib/toast";
import { forgetPantry } from "../lib/usePantry";
import ExpirySheet, { expiresLabel, inDays, USE_FIRST_DAYS } from "./ExpirySheet";
import ReceiptSheet from "./ReceiptSheet";
import RenameSheet from "./RenameSheet";
import SwipeRow from "./SwipeRow";
import Loading from "./Loading";

// „W domu” (spiżarnia): co jest w domu. Trafia tu to, co odhaczysz na liście zakupów, to, co dopiszesz
// tutaj, i produkty z paragonu (jeśli włączone w Ustawieniach). Przepisy oznaczają składniki,
// których tu nie ma, jako „brak”, a lista zakupów je pomija. Na dole „Zawsze w domu” (sól, olej…) -
// produkty, które się nie kończą; zmienia je właściciel aplikacji (lista jest wspólna dla kont).
export default function PantryView({ receipts, owner, onCount }: { receipts: boolean; owner: boolean; onCount: (count: number) => void }) {
  const [items, setItemsState] = useState<PantryItem[] | null>(null);
  const [text, setText] = useState("");
  const [editing, setEditing] = useState<PantryItem | null>(null);
  // Produkt, któremu zmieniamy nazwę (przytrzymanie albo „Zmień nazwę” w panelu terminu)
  const [renaming, setRenaming] = useState<PantryItem | null>(null);
  const [files, setFiles] = useState<File[] | null>(null);
  const [staples, setStaples] = useState<Ingredient[]>([]);
  // Panel dopisywania do „Zawsze w domu” (kafelek „+ dodaj”)
  const [addingStaple, setAddingStaple] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);
  const { toast, undoable, run } = useToast();

  const setItems = (list: PantryItem[]) => {
    setItemsState(list);
    onCount(list.length);
    forgetPantry();
  };

  const refreshStaples = () => api.listIngredients("", true).then(setStaples, () => undefined);

  useEffect(() => {
    // Najpierw odhaczenia z listy zakupów, które jeszcze nie doszły do serwera - to one zasilają spiżarnię
    sendChanges()
      .then(() => api.pantryItems())
      .then(setItems, () => setItemsState([]));
    refreshStaples();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const add = async (e: FormEvent) => {
    e.preventDefault();
    const name = text.trim();
    if (!name) return;
    setText("");
    // Ten sam produkt pod inną nazwą ("kurczak piersi" przy "pierś z kurczaka") - nie dublujemy
    const have = findSame(name, items ?? [], (i) => i.name);
    if (have) return toast(`Już masz w domu: ${have.name}`);
    const list = await run(() => api.addToPantry([name]));
    if (list) setItems(list);
  };

  // „Zużyte”: znika od razu, a naprawdę usuwamy po kilku sekundach (można cofnąć)
  const used = (item: PantryItem) => {
    setEditing(null);
    const before = items ?? [];
    setItemsState(before.filter((i) => i !== item));
    undoable(
      `Zużyte: ${item.name}`,
      () => api.removeFromPantry([item.name]).then(setItems),
      () => setItemsState(before),
    );
  };

  const setTerm = async (item: PantryItem, day: string | null) => {
    setEditing(null);
    const list = await run(() => api.setPantryExpires(item.name, day));
    if (list) setItems(list);
  };

  const rename = async (item: PantryItem, name: string) => {
    setRenaming(null);
    const list = await run(() => api.renamePantryItem(item.name, name));
    if (list) setItems(list);
  };

  const addStaple = async (name: string) => {
    setAddingStaple(false);
    if (await run(() => api.addStaple(name))) {
      forgetPantry();
      refreshStaples();
      toast(`Zawsze w domu: ${name}`);
    }
  };

  const removeStaple = async (staple: Ingredient) => {
    if (await run(() => api.setStaple(staple.id, false))) {
      forgetPantry();
      setStaples((list) => list.filter((s) => s.id !== staple.id));
    }
  };

  // Produkt z listy, który się nie kończy (sól, olej): przenosimy do „Zawsze w domu”
  const toStaples = async (item: PantryItem) => {
    setEditing(null);
    if (!(await run(() => api.addStaple(item.name)))) return;
    const list = await run(() => api.removeFromPantry([item.name]));
    if (list) setItems(list);
    refreshStaples();
    toast(`Przeniesiono do „Zawsze w domu”: ${item.name}`);
  };

  // Dopisanie do zakupów zabiera produkt ze spiżarni (serwer robi to sam)
  const toShopping = async (item: PantryItem) => {
    setEditing(null);
    if (await run(() => afterChanges(() => api.addShoppingItem(item.name)))) {
      toast(`Dopisano do zakupów: ${item.name}`);
      setItems(await api.pantryItems());
    }
  };

  if (items === null) return <Loading />;

  const soon = inDays(USE_FIRST_DAYS);
  const urgent = items.filter((i) => i.expires && i.expires <= soon).sort((a, b) => a.expires!.localeCompare(b.expires!));
  const rest = items.filter((i) => !urgent.includes(i));
  const aisles = [...new Map(rest.map((i) => [i.aisle, i.aisle_order])).entries()].sort((a, b) => a[1] - b[1]).map(([name]) => name);

  const row = (item: PantryItem) => (
    <SwipeRow key={item.name} onClick={() => setEditing(item)} onLongPress={() => setRenaming(item)} onDelete={() => used(item)} deleteLabel="Zużyte">
      <span className="grow item-text">{item.name}</span>
      {item.expires && <span className={`pantry-term ${item.expires <= soon ? "soon" : ""}`}>{expiresLabel(item.expires)}</span>}
    </SwipeRow>
  );

  return (
    <>
      <form className="row" onSubmit={add}>
        <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Dopisz, co masz, np. jajka" enterKeyHint="done" autoCapitalize="none" />
        <button disabled={!text.trim()}>Dodaj</button>
      </form>
      {(() => {
        const have = findSame(text, items ?? [], (i) => i.name);
        return have && (
          <p className="similar-hint small">
            Już masz w domu: <b>{have.name}</b>
          </p>
        );
      })()}
      {items.length > 0 && (
        <Link to="/co-ugotowac" className="button wide">
          🥕 Co z tego ugotuję?
        </Link>
      )}
      {receipts && (
        <>
          <button type="button" className="wide" onClick={() => fileInput.current?.click()}>
            📷 Dodaj z paragonu
          </button>
          <input
            ref={fileInput}
            type="file"
            accept="image/*"
            multiple
            hidden
            onChange={(e) => {
              const chosen = [...(e.target.files ?? [])].slice(0, 3);
              e.target.value = "";
              if (chosen.length) setFiles(chosen);
            }}
          />
        </>
      )}

      {items.length === 0 ? (
        <p className="muted center">
          Nic tu jeszcze nie ma. Odhacz coś na liście zakupów albo dopisz powyżej, co masz w domu - przepisy pokażą wtedy, czego brakuje.
        </p>
      ) : (
        <>
          {urgent.length > 0 && (
            <section>
              <h2 className="aisle">⏰ Zużyj najpierw</h2>
              <ul className="checklist shopping">{urgent.map(row)}</ul>
            </section>
          )}
          {aisles.map((name) => (
            <section key={name}>
              <h2 className="aisle">{name}</h2>
              <ul className="checklist shopping">{rest.filter((i) => i.aisle === name).sort((a, b) => byProduct(a.name, b.name)).map(row)}</ul>
            </section>
          ))}
          <p className="muted small center">Stuknij produkt, żeby ustawić termin, przytrzymaj, żeby zmienić nazwę. Przesuń w lewo, gdy się skończy.</p>
        </>
      )}

      <section className="staples">
        <h2 className="aisle">🧂 Zawsze w domu</h2>
        <p className="muted small">
          Nie kończą się, więc nigdy nie są „brak” i nie trafiają na listę zakupów.
          {owner ? " Stuknij, żeby usunąć." : " Listę zmienia właściciel aplikacji."}
        </p>
        <div className="chips">
          {staples.map((s) =>
            owner ? (
              <button key={s.id} type="button" className="chip" onClick={() => removeStaple(s)} aria-label={`Usuń z „Zawsze w domu”: ${s.name}`}>
                {s.name} ✕
              </button>
            ) : (
              <span key={s.id} className="chip">
                {s.name}
              </span>
            ),
          )}
          {owner && (
            <button
              type="button"
              className="chip"
              onClick={() => {
                flushSync(() => setAddingStaple(true));
                focusEditField();
              }}
            >
              ＋ dodaj
            </button>
          )}
        </div>
      </section>

      {editing && (
        <ExpirySheet
          name={editing.name}
          expires={editing.expires ?? undefined}
          onTerm={(day) => setTerm(editing, day)}
          onRemove={() => used(editing)}
          onToShopping={() => toShopping(editing)}
          onStaple={owner ? () => toStaples(editing) : undefined}
          onRename={() => {
            // Panel rysujemy od razu, żeby fokus (i klawiatura) przyszedł jeszcze w stuknięciu
            flushSync(() => {
              setEditing(null);
              setRenaming(editing);
            });
            focusEditField();
          }}
          onClose={() => setEditing(null)}
        />
      )}
      {renaming && (
        <RenameSheet title="Zmień nazwę" text={renaming.name} onClose={() => setRenaming(null)} onSave={(name) => rename(renaming, name)} />
      )}
      {addingStaple && (
        <RenameSheet title="Dodaj do „Zawsze w domu”" text="" onClose={() => setAddingStaple(false)} onSave={addStaple} />
      )}
      {files && (
        <ReceiptSheet
          files={files}
          onClose={() => setFiles(null)}
          onDone={(list) => {
            setFiles(null);
            setItems(list);
          }}
        />
      )}
    </>
  );
}
