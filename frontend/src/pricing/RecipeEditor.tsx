import { useState } from "react";
import { formatCurrency } from "../format";
import type { CostRecipe, MaterialOption } from "./contracts";

interface Props {
  itemId: string;
  itemUnit: string | null;
  recipe: CostRecipe | null;
  materials: MaterialOption[];
  onSave: (recipe: CostRecipe | null) => Promise<void>;
}

const moneyPattern = /^\d{1,7}([.,]\d{1,4})?$/;
const factorPattern = /^\d{1,5}([.,]\d{1,6})?$/;

function toDecimal(text: string): string | null {
  const trimmed = text.trim();
  if (trimmed === "") return null;
  return trimmed.replace(",", ".");
}

function fromDecimal(value: string | null | undefined): string {
  return value === null || value === undefined ? "" : value.replace(".", ",");
}

/** Reviewed cost recipe for one BoQ item: one material plus direct costs per BoQ unit. */
export function RecipeEditor({ itemId, itemUnit, recipe, materials, onSave }: Props) {
  const first = recipe?.materials[0];
  const [materialKey, setMaterialKey] = useState(first?.material_key ?? "");
  const [consumption, setConsumption] = useState(fromDecimal(first?.consumption ?? "1"));
  const [waste, setWaste] = useState(first ? String(Number(first.waste) * 100).replace(".", ",") : "0");
  const [confirmPoint, setConfirmPoint] = useState(first?.confirm_point_price ?? false);
  const [labour, setLabour] = useState(fromDecimal(recipe?.labour));
  const [equipment, setEquipment] = useState(fromDecimal(recipe?.equipment));
  const [transport, setTransport] = useState(fromDecimal(recipe?.transport));
  const [other, setOther] = useState(fromDecimal(recipe?.other_direct_cost));
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const material = materials.find((option) => option.material_key === materialKey) ?? null;

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    const money = { Lohn: labour, Gerät: equipment, Transport: transport, "Sonstige Kosten": other };
    for (const [label, value] of Object.entries(money)) {
      if (value.trim() !== "" && !moneyPattern.test(value.trim())) {
        setError(`${label}: bitte einen Eurobetrag eingeben, z. B. 25 oder 12,50.`);
        return;
      }
    }
    if (materialKey && !factorPattern.test(consumption.trim())) {
      setError("Verbrauch: bitte eine Zahl eingeben, z. B. 1 oder 0,25.");
      return;
    }
    if (materialKey && !/^\d{1,2}([.,]\d{1,2})?$/.test(waste.trim() || "0")) {
      setError("Verschnitt: bitte einen Prozentwert von 0 bis 99 eingeben.");
      return;
    }
    const direct = [labour, equipment, transport, other].map(toDecimal);
    if (!materialKey && direct.every((value) => value === null)) {
      setError("Bitte ein Material oder mindestens eine Kostenangabe eintragen.");
      return;
    }
    const wasteFraction = String(Number((waste.trim() || "0").replace(",", ".")) / 100);
    setSaving(true);
    try {
      await onSave({
        item_id: itemId,
        materials:
          materialKey && material
            ? [
                {
                  material_key: materialKey,
                  unit: material.unit,
                  consumption: toDecimal(consumption) ?? "1",
                  waste: wasteFraction,
                  confirm_point_price: confirmPoint,
                },
              ]
            : [],
        labour: direct[0],
        equipment: direct[1],
        transport: direct[2],
        other_direct_cost: direct[3],
        author: "Kalkulation (UI)",
        note: null,
      });
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Speichern fehlgeschlagen.");
    } finally {
      setSaving(false);
    }
  }

  const perUnit = itemUnit ? ` je ${itemUnit}` : " je LV-Einheit";
  return (
    <form className="recipe-editor" onSubmit={submit} aria-label="Kostenansatz">
      <h4>Kostenansatz{perUnit}</h4>
      <div className="recipe-grid">
        <label className="form-field wide">
          <span>Material aus geprüften Quellen</span>
          <select value={materialKey} onChange={(event) => setMaterialKey(event.target.value)}>
            <option value="">– kein Material –</option>
            {materials.map((option) => (
              <option key={option.material_key} value={option.material_key}>
                {option.label} · {formatCurrency(option.price)}/{option.unit} · {option.supplier}
              </option>
            ))}
          </select>
        </label>
        {materialKey && (
          <>
            <label className="form-field">
              <span>Verbrauch ({material?.unit ?? "Einheit"}{perUnit})</span>
              <input value={consumption} inputMode="decimal" onChange={(event) => setConsumption(event.target.value)} />
            </label>
            <label className="form-field">
              <span>Verschnitt (%)</span>
              <input value={waste} inputMode="decimal" onChange={(event) => setWaste(event.target.value)} />
            </label>
            <label className="checkbox-field wide">
              <input type="checkbox" checked={confirmPoint} onChange={(event) => setConfirmPoint(event.target.checked)} />
              <span>
                Einzelwert als Festwert bestätigen (nur ein Anbieter vorhanden – keine Marktspanne)
              </span>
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
      </div>
      <p className="field-hint">
        Kosten zum Ausführungszeitpunkt. Leere Felder gelten als nicht angegeben, nicht als 0. Manuelle Angaben
        zählen nicht als Marktbeobachtung.
      </p>
      {error && (
        <p className="review-error" role="alert">
          {error}
        </p>
      )}
      <div className="details-actions">
        {recipe && (
          <button type="button" className="text-button" disabled={saving} onClick={() => onSave(null)}>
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
