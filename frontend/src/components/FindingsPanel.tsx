import { formatPercent, severityLabels } from "../format";
import type { Finding } from "../types";

const checkNames: Record<string, string> = {
  R01: "Menge prüfen",
  R02: "Einheit prüfen",
  R03: "Ordnungszahl prüfen",
  R04: "Rechen- und Titelsummen prüfen",
};

const actionLabels = {
  bidder_question: "Bieterfrage",
  notice_of_concern: "Bedenkenanmeldung",
  risk_markup: "Risikozuschlag",
  change_order_note: "Nachtragsvermerk",
  none: "Keine Maßnahme",
} as const;

const severityOrder = { high: 0, medium: 1, low: 2 } as const;

interface Props {
  findings: Finding[];
  onJump: (itemId: string, quote: string) => void;
}

export function FindingsPanel({ findings, onJump }: Props) {
  const sorted = [...findings].sort((a, b) => {
    const severityDifference = severityOrder[a.severity] - severityOrder[b.severity];
    if (severityDifference) return severityDifference;
    const shareDifference = Number(b.value_share ?? -1) - Number(a.value_share ?? -1);
    return shareDifference || a.check_id.localeCompare(b.check_id);
  });

  return (
    <section className="findings-panel" aria-labelledby="findings-title">
      <div className="section-heading compact">
        <div>
          <span className="step-label">Schritt 3 · Formale Prüfung</span>
          <h2 id="findings-title">Prüfungsergebnisse nach R01–R04</h2>
        </div>
        <span className="rule-badges">R01 · R02 · R03 · R04</span>
      </div>
      {sorted.length === 0 ? (
        <div className="empty-state success-state">
          <strong>Keine formalen Auffälligkeiten durch R01–R04 gefunden.</strong>
          <p>Dies ist keine fachliche Freigabe des Leistungsverzeichnisses.</p>
        </div>
      ) : (
        <div className="finding-list">
          {sorted.map((finding) => (
            <article className={`finding-card severity-${finding.severity}`} key={finding.id}>
              <div className="finding-topline">
                <div>
                  <span className="check-id">{finding.check_id}</span>
                  <strong>{checkNames[finding.check_id] ?? "Formale Prüfung"}</strong>
                </div>
                <span className={`severity-badge ${finding.severity}`}>
                  {severityLabels[finding.severity]}
                </span>
              </div>
              <p className="finding-reasoning">{finding.reasoning}</p>
              <blockquote>„{finding.quote}“</blockquote>
              <dl className="finding-meta">
                <div>
                  <dt>Ordnungszahl(en)</dt>
                  <dd>{finding.item_numbers.join(", ")}</dd>
                </div>
                <div>
                  <dt>Maßnahme</dt>
                  <dd>{actionLabels[finding.action]}</dd>
                </div>
                <div>
                  <dt>Wertanteil</dt>
                  <dd>{formatPercent(finding.value_share)}</dd>
                </div>
                <div>
                  <dt>Quelle</dt>
                  <dd>Regelwerk</dd>
                </div>
              </dl>
              {finding.item_ids.length > 0 && (
                <button
                  className="source-link"
                  type="button"
                  onClick={() => onJump(finding.item_ids[0], finding.quote)}
                >
                  Position und Textstelle anzeigen →
                </button>
              )}
            </article>
          ))}
        </div>
      )}
    </section>
  );
}
