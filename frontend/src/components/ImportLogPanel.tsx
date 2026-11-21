import { formatCurrency, formatDecimal } from "../format";
import type { ImportIssue, ImportLog } from "../types";

interface Props {
  log: ImportLog;
  remarks: string[];
}

function totalLabel(log: ImportLog): string {
  if (log.total_status === "unpriced" || log.total_amount === null) return "nicht bepreist";
  if (log.total_status === "partial") {
    return `${formatCurrency(log.total_amount)} (Teilsumme)`;
  }
  return formatCurrency(log.total_amount);
}

/** "Seite 3, Zeile 12:", "Seite 3:" (PDF) or "Zeile 12:" (other formats); empty without location. */
function locationLabel(issue: ImportIssue): string {
  const page = issue.page ?? null;
  if (page !== null && issue.line !== null) return `Seite ${page}, Zeile ${issue.line}:`;
  if (page !== null) return `Seite ${page}:`;
  if (issue.line !== null) return `Zeile ${issue.line}:`;
  return "";
}

function IssueList({ issues }: { issues: ImportIssue[] }) {
  return (
    <ul>
      {issues.map((issue, index) => {
        const location = locationLabel(issue);
        return (
          <li key={`${issue.page ?? "x"}-${issue.line ?? "unbekannt"}-${index}`}>
            {location && <span>{location} </span>}
            {issue.item_number && <span>OZ {issue.item_number}: </span>}
            {issue.message}
          </li>
        );
      })}
    </ul>
  );
}

export function ImportLogPanel({ log, remarks }: Props) {
  const incomplete = log.unreadable.length > 0;
  return (
    <section className="import-log" aria-labelledby="import-log-title">
      <div className="section-heading compact">
        <div>
          <span className="step-label">Schritt 2 · Importprotokoll</span>
          <h2 id="import-log-title">Leistungsverzeichnis eingelesen</h2>
        </div>
        <div className="finding-badges">
          {log.uncertain && <span className="uncertain-badge">unsicher</span>}
          {incomplete ? (
            <span className="status-badge warning">Import unvollständig</span>
          ) : (
            <span className="status-badge success">Import abgeschlossen</span>
          )}
        </div>
      </div>
      {log.uncertain && (
        <p className="uncertain-note" role="note">
          Aus PDF regelbasiert erkannt – Positionen, Mengen und Preise mit dem Original abgleichen.
        </p>
      )}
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
          <strong>{totalLabel(log)}</strong>
        </div>
        <div className="metric">
          <span>Nicht lesbare Stellen</span>
          <strong>{formatDecimal(log.unreadable.length.toString(), 0)}</strong>
        </div>
      </div>
      {log.unreadable.length > 0 && (
        <details className="issue-details" open>
          <summary>Nicht lesbare Stellen ({log.unreadable.length})</summary>
          <IssueList issues={log.unreadable} />
        </details>
      )}
      {log.warnings.length > 0 && (
        <details className="issue-details" open>
          <summary>Warnungen zum Import ({log.warnings.length})</summary>
          <IssueList issues={log.warnings} />
        </details>
      )}
      {remarks.length > 0 && (
        <details className="remarks document-remarks">
          <summary>Vorbemerkungen zum Leistungsverzeichnis ({remarks.length})</summary>
          {remarks.map((remark, index) => (
            <p key={index}>{remark}</p>
          ))}
        </details>
      )}
    </section>
  );
}
