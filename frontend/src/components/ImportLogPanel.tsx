import { formatCurrency, formatDecimal } from "../format";
import type { ImportLog } from "../types";

export function ImportLogPanel({ log }: { log: ImportLog }) {
  const totalLabel =
    log.total_status === "unpriced"
      ? "Unbewertet"
      : log.total_status === "partial"
        ? "Nur teilweise bewertet"
        : formatCurrency(log.total_amount);

  return (
    <section className="import-log" aria-labelledby="import-log-title">
      <div className="section-heading compact">
        <div>
          <span className="step-label">Schritt 2 · Importprotokoll</span>
          <h2 id="import-log-title">Leistungsverzeichnis eingelesen</h2>
        </div>
        <span className="status-badge success">Import abgeschlossen</span>
      </div>
      <div className="metric-grid">
        <div className="metric">
          <span>Titel und Untertitel</span>
          <strong>{formatDecimal(log.title_count.toString(), 0)}</strong>
        </div>
        <div className="metric">
          <span>Positionen</span>
          <strong>{formatDecimal(log.item_count.toString(), 0)}</strong>
        </div>
        <div className="metric">
          <span>LV-Summe</span>
          <strong>{totalLabel}</strong>
        </div>
        <div className="metric">
          <span>Nicht lesbare Stellen</span>
          <strong>{formatDecimal(log.unreadable.length.toString(), 0)}</strong>
        </div>
      </div>
      {log.unreadable.length > 0 && (
        <details className="issue-details" open>
          <summary>Hinweise zum Import</summary>
          <ul>
            {log.unreadable.map((issue, index) => (
              <li key={`${issue.line ?? "unbekannt"}-${index}`}>
                {issue.line !== null && <span>Zeile {issue.line}: </span>}
                {issue.item_number && <span>OZ {issue.item_number}: </span>}
                {issue.message}
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}
