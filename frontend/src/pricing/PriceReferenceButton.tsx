import { useState } from "react";
import { addPriceReference, type PriceReferenceResult } from "./api";

interface Props {
  projectId: string;
  defaultLabel: string;
  save?: typeof addPriceReference;
}

/** F4.1: offers a priced BoQ as price reference (text, unit, EP, project, year). */
export function PriceReferenceButton({ projectId, defaultLabel, save = addPriceReference }: Props) {
  const [open, setOpen] = useState(false);
  const [label, setLabel] = useState(defaultLabel);
  const [year, setYear] = useState(String(new Date().getFullYear()));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<PriceReferenceResult | null>(null);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    if (label.trim().length < 2) return setError("Bitte einen Projektnamen mit mindestens 2 Zeichen eingeben.");
    if (!/^\d{4}$/.test(year) || Number(year) < 1990 || Number(year) > 2100) return setError("Bitte ein Jahr zwischen 1990 und 2100 eingeben.");
    setBusy(true);
    try {
      setResult(await save(projectId, label.trim(), Number(year)));
      setOpen(false);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Übernahme fehlgeschlagen.");
    } finally {
      setBusy(false);
    }
  }

  if (result && !open) {
    return (
      <span className="saved-note" role="status">
        Preisreferenz gespeichert: {result.added} neue Positionen
        {result.unchanged ? `, ${result.unchanged} bereits vorhanden` : ""}
        {result.skipped_without_price_or_text ? `, ${result.skipped_without_price_or_text} ohne Preis/Text übersprungen` : ""}.
      </span>
    );
  }
  if (!open) {
    return (
      <button type="button" className="secondary-button" onClick={() => setOpen(true)}>
        Als Preisreferenz übernehmen
      </button>
    );
  }
  return (
    <form className="reference-form" onSubmit={submit} aria-label="Als Preisreferenz übernehmen">
      <label>
        <span>Projekt</span>
        <input value={label} maxLength={80} onChange={(event) => setLabel(event.target.value)} />
      </label>
      <label>
        <span>Jahr der Preise</span>
        <input value={year} inputMode="numeric" maxLength={4} onChange={(event) => setYear(event.target.value)} />
      </label>
      <button type="submit" className="primary-button" disabled={busy}>
        {busy ? "Wird gespeichert …" : "Übernehmen"}
      </button>
      <button type="button" className="text-button" onClick={() => setOpen(false)} disabled={busy}>
        Abbrechen
      </button>
      {error && (
        <p className="review-error" role="alert">
          {error}
        </p>
      )}
    </form>
  );
}
