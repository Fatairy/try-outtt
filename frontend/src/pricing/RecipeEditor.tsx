import { useMemo, useState } from "react";
import { formatCurrency } from "../format";
import type { CostComponent, CostRecipe, MaterialOption } from "./contracts";
import { fractionToPercentText, parseGermanNumber, percentToFraction, toGermanInput } from "./numbers";

interface Props {
  itemId: string;
  itemUnit: string | null;
  recipe: CostRecipe | null;
  materials: MaterialOption[];
  onSave: (recipe: CostRecipe | null) => Promise<void>;
}

const MAX_AMOUNT = 1e9;

/** German amount -> canonical decimal, "" -> null; throws a German message when invalid. */
function amount(label: string, text: string, maxDecimals = 4): string | null {
  if (text.trim() === "") return null;
  const value = parseGermanNumber(text);
  if (value === null || value.startsWith("-")) throw new Error(`${label}: bitte eine Zahl mit Komma eingeben, z. B. 25 oder 1.250,50.`);
  const [intPart, fraction = ""] = value.split(".");
  if (fraction.length > maxDecimals) throw new Error(`${label}: höchstens ${maxDecimals} Nachkommastellen.`);
  if (Number(intPart) >= MAX_AMOUNT) throw new Error(`${label}: der Wert ist zu groß.`);
  return value;
}

/** Reviewed cost recipe for one BoQ item: one material plus direct costs per BoQ unit. */
export function RecipeEditor({ itemId, itemUnit, recipe, materials, onSave }: Props) {
  const first = recipe?.materials[0];
  const options = useMemo(() => {
    const seen = new Set<string>();
    return materials.filter((option) => (seen.has(option.material_key) ? false : (seen.add(option.material_key), true)));
  }, [materials]);
  const [materialKey, setMaterialKey] = useState(first?.material_key ?? "");
  const [consumption, setConsumption] = useState(toGermanInput(first?.consumption ?? "1"));
  const [waste, setWaste] = useState(first ? fractionToPercentText(first.waste) : "0");
  const [confirmPoint, setConfirmPoint] = useState(first?.confirm_point_price ?? false);
  const [confirmTerms, setConfirmTerms] = useState(first?.confirm_terms ?? false);
  const [labour, setLabour] = useState(toGermanInput(recipe?.labour));
  const [equipment, setEquipment] = useState(toGermanInput(recipe?.equipment));
  const [transport, setTransport] = useState(toGermanInput(recipe?.transport));
  const [other, setOther] = useState(toGermanInput(recipe?.other_direct_cost));
  const [includedElsewhere, setIncludedElsewhere] = useState((recipe?.included_elsewhere ?? []).length > 0);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const material = options.find((option) => option.material_key === materialKey) ?? null;
  const materialMissing = Boolean(materialKey) && material === null;

  async function guarded(action: () => Promise<void>) {
    setError(null);
    setSaving(true);
    try {
      await action();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Speichern fehlgeschlagen.");
    } finally {
      setSaving(false);
    }
  }

  function build(): CostRecipe {
    if (materialMissing) throw new Error("Das gewählte Material ist nicht mehr im Katalog. Bitte neu auswählen.");
    const direct = {
      labour: amount("Lohn", labour),
      equipment: amount("Gerät", equipment),
      transport: amount("Transport", transport),
      other_direct_cost: amount("Sonstige Kosten", other),
    };
    const consumptionValue = materialKey ? amount("Verbrauch", consumption, 6) : null;
    if (materialKey && (consumptionValue === null || Number(consumptionValue) === 0)) {
      throw new Error("Verbrauch: bitte eine Menge größer 0 eingeben, z. B. 1 oder 0,25.");
    }
    const wasteFraction = materialKey ? percentToFraction(waste.trim() === "" ? "0" : waste) : "0";
    if (wasteFraction === null || Number(wasteFraction) < 0 || Number(wasteFraction) >= 1) {
      throw new Error("Verschnitt: bitte einen Prozentwert von 0 bis unter 100 eingeben, z. B. 5 oder 2,5.");
    }
    if (!materialKey && Object.values(direct).every((value) => value === null)) {
      throw new Error("Bitte ein Material oder mindestens eine Kostenangabe eintragen.");
    }
    const components: [CostComponent, string | null][] = [
      ["labour", direct.labour],
      ["equipment", direct.equipment],
      ["transport", direct.transport],
    ];
    return {
      item_id: itemId,
      materials:
        materialKey && material
          ? [
              {
                material_key: materialKey,
                unit: material.unit,
                consumption: consumptionValue!,
                waste: wasteFraction,
                confirm_point_price: confirmPoint,
                confirm_terms: confirmTerms,
              },
            ]
          : [],
      ...direct,
      included_elsewhere: includedElsewhere ? components.filter(([, value]) => value === null).map(([key]) => key) : [],
      author: "Kalkulation (UI)",
      note: null,
    };
  }

  const perUnit = itemUnit ? ` je ${itemUnit}` : " je LV-Einheit";
  return (
    <form
      className="recipe-editor"
      aria-label="Kostenansatz"
      onSubmit={(event) => {
        event.preventDefault();
        void guarded(async () => onSave(build()));
      }}
    >
      <h4>Kostenansatz{perUnit}</h4>
      <div className="recipe-grid">
        <label className="form-field wide">
          <span>Material aus geprüften Quellen</span>
          <select value={materialKey} onChange={(event) => setMaterialKey(event.target.value)}>
            <option value="">– kein Material –</option>
            {materialMissing && <option value={materialKey}>Nicht mehr im Katalog</option>}
            {options.map((option) => (
              <option key={option.material_key} value={option.material_key}>
                {option.label} · {formatCurrency(option.price)}/{option.unit} · {option.supplier}
              </option>
            ))}
          </select>
        </label>
        {materialKey && (
          <>
            <label className="form-field">
              <span>
                Verbrauch ({material?.unit ?? "Einheit"}
                {perUnit})
              </span>
              <input value={consumption} inputMode="decimal" onChange={(event) => setConsumption(event.target.value)} />
            </label>
            <label className="form-field">
              <span>Verschnitt (%)</span>
              <input value={waste} inputMode="decimal" onChange={(event) => setWaste(event.target.value)} />
            </label>
            <label className="checkbox-field wide">
              <input type="checkbox" checked={confirmPoint} onChange={(event) => setConfirmPoint(event.target.checked)} />
              <span>Einzelwert als Festwert bestätigen (nur ein Anbieter vorhanden – keine Marktspanne)</span>
            </label>
            <label className="checkbox-field wide">
              <input type="checkbox" checked={confirmTerms} onChange={(event) => setConfirmTerms(event.target.checked)} />
              <span>Liefer- und Regionsbedingungen der Quelle geprüft (unbekannte Lieferbasis als vergleichbar bestätigen)</span>
            </label>
          </>
        )}
        <label className="form-field">
          <span>Lohn (€{perUnit})</span>
          <input value={labour} inputMode="decimal" onChange={(event) => setLabour(event.target.value)} />
        </label>
        <label className="form-field">
          <span>Gerät (€{perUnit})</span>
          <input value={equipment} inputMode="decimal" onChange={(event) => setEquipment(event.target.value)} />
        </label>
        <label className="form-field">
          <span>Transport (€{perUnit})</span>
          <input value={transport} inputMode="decimal" onChange={(event) => setTransport(event.target.value)} />
        </label>
        <label className="form-field">
          <span>Sonstige direkte Kosten (€{perUnit})</span>
          <input value={other} inputMode="decimal" onChange={(event) => setOther(event.target.value)} />
        </label>
        <label className="checkbox-field wide">
          <input
            type="checkbox"
            checked={includedElsewhere}
            onChange={(event) => setIncludedElsewhere(event.target.checked)}
          />
          <span>Leer gelassene Lohn-, Geräte- oder Transportkosten sind in den übrigen Angaben enthalten (bestätigt)</span>
        </label>
      </div>
      <p className="field-hint">
        Kosten zum Ausführungszeitpunkt, Komma als Dezimaltrennzeichen. Leere Felder gelten als nicht angegeben,
        nicht als 0. Manuelle Angaben zählen nicht als Marktbeobachtung.
      </p>
      {error && (
        <p className="review-error" role="alert">
          {error}
        </p>
      )}
      <div className="details-actions">
        {recipe && (
          <button type="button" className="text-button" disabled={saving} onClick={() => void guarded(() => onSave(null))}>
            Kostenansatz entfernen
          </button>
        )}
        <button type="submit" className="primary-button" disabled={saving}>
          {saving ? "Wird gespeichert …" : "Kostenansatz speichern"}
        </button>
      </div>
    </form>
  );
}
