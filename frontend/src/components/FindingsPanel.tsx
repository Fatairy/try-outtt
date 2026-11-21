import { useId, useMemo, useState } from "react";
import { formatDecimal, formatPercent, severityLabels } from "../format";
import type { BoQNode, Finding, Item } from "../types";

const checkNames: Record<string, string> = {
  R01: "Menge prüfen",
  R02: "Einheit prüfen",
  R03: "Ordnungszahl prüfen",
  R04: "Rechen- und Titelsummen prüfen",
  R05: "Langtext prüfen",
  R06: "Einheit zur Leistung prüfen",
  R07: "Dublette prüfen",
  R08: "Mengenausreißer prüfen",
  R09: "Einheitspreis prüfen",
  R10: "Pauschale mit hohem Wertanteil",
};

const actionLabels = {
  bidder_question: "Bieterfrage",
  notice_of_concern: "Bedenkenanmeldung",
  risk_markup: "Risikozuschlag",
  change_order_note: "Nachtragsvermerk",
  none: "Keine Maßnahme",
} as const;

const categoryLabels = {
  error: "Fehler",
  risk: "Risiko",
  change_order: "Nachtrag",
} as const;

const sourceLabels = { rule: "Regel", model: "Modell" } as const;

// Wording of the filter options as used in the requirements (F2.3).
const severityFilterLabels = { high: "hoch", medium: "mittel", low: "niedrig" } as const;

const severityOrder = { high: 0, medium: 1, low: 2 } as const;

const ALL = "all";

interface Props {
  findings: Finding[];
  nodes: BoQNode[];
  items: Item[];
  onJump: (itemId: string, quote: string) => void;
}

interface TitleOption {
  node: BoQNode;
  depth: number;
}

/** Nodes in tree order (parents before their children) with their nesting depth. */
function orderedTitles(nodes: BoQNode[]): TitleOption[] {
  const children = new Map<string | null, BoQNode[]>();
  const known = new Set(nodes.map((node) => node.id));
  for (const node of nodes) {
    const parent = node.parent_id && known.has(node.parent_id) ? node.parent_id : null;
    children.set(parent, [...(children.get(parent) ?? []), node]);
  }
  const result: TitleOption[] = [];
  const visit = (parent: string | null, depth: number) => {
    for (const node of children.get(parent) ?? []) {
      result.push({ node, depth });
      visit(node.id, depth + 1);
    }
  };
  visit(null, 0);
  return result;
}

/** The node itself and all nodes below it. */
function withDescendants(nodes: BoQNode[], nodeId: string): Set<string> {
  const included = new Set<string>([nodeId]);
  let changed = true;
  while (changed) {
    changed = false;
    for (const node of nodes) {
      if (node.parent_id && included.has(node.parent_id) && !included.has(node.id)) {
        included.add(node.id);
        changed = true;
      }
    }
  }
  return included;
}

export function FindingsPanel({ findings, nodes, items, onJump }: Props) {
  const idPrefix = useId();
  const [category, setCategory] = useState(ALL);
  const [severity, setSeverity] = useState(ALL);
  const [titleId, setTitleId] = useState(ALL);
  const [source, setSource] = useState(ALL);

  const titles = useMemo(() => orderedTitles(nodes), [nodes]);
  const nodeOfItem = useMemo(() => new Map(items.map((item) => [item.id, item.node_id])), [items]);

  const visible = useMemo(() => {
    const allowedNodes = titleId === ALL ? null : withDescendants(nodes, titleId);
    const matches = findings.filter((finding) => {
      if (category !== ALL && finding.category !== category) return false;
      if (severity !== ALL && finding.severity !== severity) return false;
      if (source !== ALL && finding.source !== source) return false;
      if (allowedNodes) {
        const inTitle = finding.item_ids.some((itemId) => {
          const nodeId = nodeOfItem.get(itemId);
          return nodeId != null && allowedNodes.has(nodeId);
        });
        if (!inTitle) return false;
      }
      return true;
    });
    return matches.sort((a, b) => {
      const severityDifference = severityOrder[a.severity] - severityOrder[b.severity];
      if (severityDifference) return severityDifference;
      const shareDifference = Number(b.value_share ?? -1) - Number(a.value_share ?? -1);
      return shareDifference || a.check_id.localeCompare(b.check_id);
    });
  }, [category, findings, nodeOfItem, nodes, severity, source, titleId]);

  const filtersActive =
    category !== ALL || severity !== ALL || titleId !== ALL || source !== ALL;

  function resetFilters() {
    setCategory(ALL);
    setSeverity(ALL);
    setTitleId(ALL);
    setSource(ALL);
  }

  return (
    <section className="findings-panel" aria-labelledby="findings-title">
      <div className="section-heading compact">
        <div>
          <span className="step-label">Schritt 3 · Formale Prüfung</span>
          <h2 id="findings-title">Prüfungsergebnisse nach R01–R10</h2>
        </div>
        <span className="rule-badges">R01 · R02 · R03 · R04 · R05 · R06 · R07 · R08 · R09 · R10</span>
      </div>

      {findings.length === 0 ? (
        <div className="empty-state success-state">
          <strong>Keine formalen Auffälligkeiten durch R01–R10 gefunden.</strong>
          <p>Dies ist keine fachliche Freigabe des Leistungsverzeichnisses.</p>
        </div>
      ) : (
        <>
          <div className="filter-bar" role="group" aria-label="Befunde filtern">
            <label htmlFor={`${idPrefix}-category`}>
              <span>Kategorie</span>
              <select
                id={`${idPrefix}-category`}
                value={category}
                onChange={(event) => setCategory(event.target.value)}
              >
                <option value={ALL}>Alle</option>
                <option value="error">{categoryLabels.error}</option>
                <option value="risk">{categoryLabels.risk}</option>
                <option value="change_order">{categoryLabels.change_order}</option>
              </select>
            </label>
            <label htmlFor={`${idPrefix}-severity`}>
              <span>Schwere</span>
              <select
                id={`${idPrefix}-severity`}
                value={severity}
                onChange={(event) => setSeverity(event.target.value)}
              >
                <option value={ALL}>Alle</option>
                <option value="high">{severityFilterLabels.high}</option>
                <option value="medium">{severityFilterLabels.medium}</option>
                <option value="low">{severityFilterLabels.low}</option>
              </select>
            </label>
            <label htmlFor={`${idPrefix}-title`}>
              <span>Titel</span>
              <select
                id={`${idPrefix}-title`}
                value={titleId}
                onChange={(event) => setTitleId(event.target.value)}
              >
                <option value={ALL}>Alle Titel</option>
                {titles.map(({ node, depth }) => (
                  <option key={node.id} value={node.id}>
                    {" ".repeat(depth)}
                    {node.id} {node.name}
                  </option>
                ))}
              </select>
            </label>
            <label htmlFor={`${idPrefix}-source`}>
              <span>Quelle</span>
              <select
                id={`${idPrefix}-source`}
                value={source}
                onChange={(event) => setSource(event.target.value)}
              >
                <option value={ALL}>Alle</option>
                <option value="rule">{sourceLabels.rule}</option>
                <option value="model">{sourceLabels.model}</option>
              </select>
            </label>
            <div className="filter-summary">
              <span role="status">
                {formatDecimal(visible.length.toString(), 0)} von{" "}
                {formatDecimal(findings.length.toString(), 0)} Befunden
              </span>
              {filtersActive && (
                <button type="button" className="text-button" onClick={resetFilters}>
                  Filter zurücksetzen
                </button>
              )}
            </div>
          </div>

          {visible.length === 0 ? (
            <div className="empty-state">
              <strong>Keine Befunde für diese Filter.</strong>
              <p>Bitte die Auswahl ändern oder die Filter zurücksetzen.</p>
            </div>
          ) : (
            <div className="finding-list">
              {visible.map((finding) => (
                <article className={`finding-card severity-${finding.severity}`} key={finding.id}>
                  <div className="finding-topline">
                    <div>
                      <span className="check-id">{finding.check_id}</span>
                      <strong>{checkNames[finding.check_id] ?? "Prüfung"}</strong>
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
                      <dt>Kategorie</dt>
                      <dd>{categoryLabels[finding.category]}</dd>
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
                      <dd>{sourceLabels[finding.source]}</dd>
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
        </>
      )}
    </section>
  );
}
