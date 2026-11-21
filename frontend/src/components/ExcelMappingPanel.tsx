import { useEffect, useId, useState } from "react";
import { excelFields } from "../format";
import type { ExcelField, ExcelMapping, ExcelPreview } from "../types";

type Columns = Partial<Record<ExcelField, number>>;

interface Props {
  preview: ExcelPreview;
  /** Mapping to start with, e.g. the mapping of the project that is being corrected. */
  initialMapping?: ExcelMapping | null;
  busy: boolean;
  onChangeSheet: (sheet: string) => void;
  onChangeHeaderRow: (row: number) => void;
  onConfirm: (mapping: ExcelMapping) => void;
  onCancel: () => void;
}

/** Only columns that exist in the preview can be selected. */
function startColumns(preview: ExcelPreview, initialMapping?: ExcelMapping | null): Columns {
  const known = new Set(preview.columns.map((column) => column.index));
  const source = (initialMapping ?? preview.mapping).columns;
  const columns: Columns = {};
  for (const { field } of excelFields) {
    const index = source[field];
    if (index !== undefined && known.has(index)) columns[field] = index;
  }
  return columns;
}

function parseHeaderRow(text: string): number | null {
  const value = Number(text);
  return /^\d+$/.test(text.trim()) && Number.isInteger(value) && value >= 1 ? value : null;
}

export function ExcelMappingPanel({
  preview,
  initialMapping,
  busy,
  onChangeSheet,
  onChangeHeaderRow,
  onConfirm,
  onCancel,
}: Props) {
  const id = useId();
  const [columns, setColumns] = useState<Columns>(() => startColumns(preview, initialMapping));
  const [headerRowText, setHeaderRowText] = useState(String(preview.mapping.header_row));

  // A new preview (other sheet or header row) brings its own mapping.
  useEffect(() => {
    setColumns(startColumns(preview, initialMapping));
    setHeaderRowText(String(preview.mapping.header_row));
  }, [preview, initialMapping]);

  const usage = new Map<number, number>();
  for (const index of Object.values(columns)) {
    if (index !== undefined) usage.set(index, (usage.get(index) ?? 0) + 1);
  }
  const isDuplicate = (field: ExcelField) => {
    const index = columns[field];
    return index !== undefined && (usage.get(index) ?? 0) > 1;
  };
  const hasDuplicate = excelFields.some(({ field }) => isDuplicate(field));
  const missingRequired = excelFields.some(
    ({ field, required }) => required && columns[field] === undefined,
  );
  const typedHeaderRow = parseHeaderRow(headerRowText);
  const headerRowPending = typedHeaderRow !== preview.mapping.header_row;
  const canConfirm = !busy && !hasDuplicate && !missingRequired && !headerRowPending;

  function select(field: ExcelField, value: string) {
    setColumns((current) => {
      const next = { ...current };
      if (value === "") delete next[field];
      else next[field] = Number(value);
      return next;
    });
  }

  function commitHeaderRow() {
    if (typedHeaderRow !== null && typedHeaderRow !== preview.mapping.header_row) {
      onChangeHeaderRow(typedHeaderRow);
    }
  }

  function confirm() {
    if (!canConfirm) return;
    onConfirm({
      sheet: preview.mapping.sheet,
      header_row: preview.mapping.header_row,
      columns,
    });
  }

  return (
    <section className="mapping-panel" aria-labelledby={`${id}-title`}>
      <div className="section-heading compact">
        <div>
          <span className="step-label">Schritt 1b · Spalten zuordnen</span>
          <h2 id={`${id}-title`}>Excel-Spalten zuordnen</h2>
        </div>
        <span className="mapping-file">{preview.filename}</span>
      </div>

      <p className={preview.detected ? "mapping-notice" : "mapping-notice warn"} role="status">
        {preview.detected
          ? "Die Spalten wurden automatisch erkannt. Bitte die Zuordnung prüfen und bei Bedarf ändern."
          : "Spalten konnten nicht automatisch erkannt werden – bitte zuordnen."}
      </p>

      <div className="mapping-sheet-row">
        <label htmlFor={`${id}-sheet`}>Tabellenblatt</label>
        <select
          id={`${id}-sheet`}
          value={preview.mapping.sheet}
          disabled={busy}
          onChange={(event) => onChangeSheet(event.target.value)}
        >
          {preview.sheets.map((sheet) => (
            <option key={sheet} value={sheet}>
              {sheet}
            </option>
          ))}
        </select>
        <label htmlFor={`${id}-header-row`}>Kopfzeile</label>
        <input
          id={`${id}-header-row`}
          type="number"
          min={1}
          step={1}
          inputMode="numeric"
          value={headerRowText}
          disabled={busy}
          onChange={(event) => setHeaderRowText(event.target.value)}
          onBlur={commitHeaderRow}
          onKeyDown={(event) => {
            if (event.key === "Enter") {
              event.preventDefault();
              commitHeaderRow();
            }
          }}
        />
      </div>
      {headerRowPending && (
        <p className="field-error" role="status">
          Kopfzeile mit Tab oder Eingabetaste übernehmen (Zeilennummer ab 1).
        </p>
      )}

      <div className="mapping-grid">
        {excelFields.map(({ field, label, required }) => (
          <div className="mapping-field" key={field}>
            <label htmlFor={`${id}-${field}`}>{required ? `${label}*` : label}</label>
            <select
              id={`${id}-${field}`}
              value={columns[field] === undefined ? "" : String(columns[field])}
              disabled={busy}
              onChange={(event) => select(field, event.target.value)}
            >
              <option value="">— nicht zugeordnet —</option>
              {preview.columns.map((column) => (
                <option key={column.index} value={column.index}>
                  {column.header ? `Spalte ${column.letter} · ${column.header}` : `Spalte ${column.letter}`}
                </option>
              ))}
            </select>
            {isDuplicate(field) && <span className="field-error">Spalte doppelt zugeordnet</span>}
          </div>
        ))}
      </div>

      {missingRequired && (
        <p className="field-error" role="status">
          Ordnungszahl (OZ) und Kurztext müssen zugeordnet sein.
        </p>
      )}

      <div className="table-scroll mapping-table">
        <table>
          <thead>
            <tr>
              <th>Spalte</th>
              <th>Überschrift</th>
              <th>Beispielwerte</th>
            </tr>
          </thead>
          <tbody>
            {preview.columns.map((column) => (
              <tr key={column.index}>
                <td>{column.letter}</td>
                <td>{column.header || <span className="muted">(ohne Überschrift)</span>}</td>
                <td>{column.samples.join(" | ")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="mapping-actions">
        <button className="text-button" type="button" disabled={busy} onClick={onCancel}>
          Abbrechen
        </button>
        <button className="primary-button" type="button" disabled={!canConfirm} onClick={confirm}>
          {busy ? "Wird importiert und geprüft …" : "Importieren und prüfen"}
        </button>
      </div>
    </section>
  );
}
