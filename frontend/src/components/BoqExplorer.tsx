import { useEffect, useMemo, useState } from "react";
import { formatCurrency, formatDecimal, itemTypeLabels } from "../format";
import type { BoQNode, Item, ItemType } from "../types";
import { HighlightedText } from "./HighlightedText";

interface Props {
  nodes: BoQNode[];
  items: Item[];
  focusItemId: string | null;
  focusQuote: string;
}

interface TreeEntry {
  node: BoQNode;
  children: TreeEntry[];
}

function buildTree(nodes: BoQNode[]): TreeEntry[] {
  const entries = new Map(nodes.map((node) => [node.id, { node, children: [] as TreeEntry[] }]));
  const roots: TreeEntry[] = [];
  for (const entry of entries.values()) {
    const parent = entry.node.parent_id ? entries.get(entry.node.parent_id) : undefined;
    if (parent) parent.children.push(entry);
    else roots.push(entry);
  }
  return roots;
}

const ALL_TYPES = "all";
const itemTypes: ItemType[] = ["normal", "contingency", "alternative"];

const kindLabels = { lot: "Los", title: "Titel", subtitle: "Untertitel" } as const;

/** Bedarfsposition shows whether its Gesamtbetrag (GB) counts towards the LV total. */
function typeLabel(item: Item): string {
  if (item.item_type === "contingency") {
    return `${itemTypeLabels.contingency} · ${item.in_total ? "mit GB" : "ohne GB"}`;
  }
  return itemTypeLabels[item.item_type];
}

function typeHint(item: Item): string | undefined {
  if (item.item_type !== "contingency") return undefined;
  return item.in_total
    ? "Gesamtbetrag (GB) ist in der LV-Summe enthalten"
    : "Gesamtbetrag (GB) ist nicht in der LV-Summe enthalten";
}

function TreeNodes({
  entries,
  selected,
  onSelect,
}: {
  entries: TreeEntry[];
  selected: string | null;
  onSelect: (id: string) => void;
}) {
  return (
    <ul className="tree-list">
      {entries.map(({ node, children }) => (
        <li key={node.id}>
          <details open>
            <summary>
              <button
                type="button"
                className={selected === node.id ? "tree-button selected" : "tree-button"}
                onClick={() => onSelect(node.id)}
              >
                <span className="tree-kind">{kindLabels[node.kind]}</span>
                <span>{node.name || "Ohne Bezeichnung"}</span>
              </button>
            </summary>
            {children.length > 0 && (
              <TreeNodes entries={children} selected={selected} onSelect={onSelect} />
            )}
          </details>
        </li>
      ))}
    </ul>
  );
}

export function BoqExplorer({ nodes, items, focusItemId, focusQuote }: Props) {
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [typeFilter, setTypeFilter] = useState<ItemType | typeof ALL_TYPES>(ALL_TYPES);
  const tree = useMemo(() => buildTree(nodes), [nodes]);
  const selectedNode = nodes.find((node) => node.id === selectedNodeId);

  const includedNodes = useMemo(() => {
    if (!selectedNodeId) return null;
    const included = new Set<string>([selectedNodeId]);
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
  }, [nodes, selectedNodeId]);

  const filteredItems = useMemo(() => {
    const needle = search.trim().toLocaleLowerCase("de-DE");
    return items.filter((item) => {
      if (includedNodes && (!item.node_id || !includedNodes.has(item.node_id))) return false;
      if (typeFilter !== ALL_TYPES && item.item_type !== typeFilter) return false;
      if (!needle) return true;
      return [item.oz, item.short_text, item.long_text, item.unit ?? ""]
        .join(" ")
        .toLocaleLowerCase("de-DE")
        .includes(needle);
    });
  }, [includedNodes, items, search, typeFilter]);

  useEffect(() => {
    if (!focusItemId) return;
    document.getElementById(`position-${focusItemId}`)?.scrollIntoView({ block: "center" });
  }, [focusItemId]);

  return (
    <section className="boq-explorer" aria-label="Leistungsverzeichnis">
      <aside className="boq-tree">
        <div className="panel-header">
          <h3>Struktur</h3>
          <button type="button" className="text-button" onClick={() => setSelectedNodeId(null)}>
            Alle Titel
          </button>
        </div>
        {tree.length > 0 ? (
          <TreeNodes entries={tree} selected={selectedNodeId} onSelect={setSelectedNodeId} />
        ) : (
          <p className="muted">Keine Titelstruktur im LV erkannt.</p>
        )}
      </aside>
      <div className="boq-table-panel">
        <div className="table-tools">
          <label>
            <span className="visually-hidden">Positionen durchsuchen</span>
            <input
              type="search"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="OZ, Kurztext oder Langtext suchen …"
            />
          </label>
          <label className="type-filter">
            <span>Positionsart</span>
            <select
              value={typeFilter}
              onChange={(event) => setTypeFilter(event.target.value as ItemType | typeof ALL_TYPES)}
            >
              <option value={ALL_TYPES}>Alle</option>
              {itemTypes.map((type) => (
                <option key={type} value={type}>
                  {itemTypeLabels[type]}
                </option>
              ))}
            </select>
          </label>
          <span>
            {formatDecimal(filteredItems.length.toString(), 0)} von{" "}
            {formatDecimal(items.length.toString(), 0)} Positionen
          </span>
        </div>
        {selectedNode?.preliminary_remarks.length ? (
          <div className="remarks">
            <strong>Vorbemerkungen zu {selectedNode.name || "dem Titel"}</strong>
            {selectedNode.preliminary_remarks.map((remark, index) => (
              <p key={index}>{remark}</p>
            ))}
          </div>
        ) : null}
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>OZ</th>
                <th>Leistungsbeschreibung</th>
                <th>Menge</th>
                <th>Einheit</th>
                <th>EP</th>
                <th>GP</th>
                <th>Typ</th>
              </tr>
            </thead>
            <tbody>
              {filteredItems.map((item) => {
                const isFocused = focusItemId === item.id;
                // A quote that only occurs in the Langtext needs the details element open.
                const quoteInLongText =
                  isFocused &&
                  focusQuote !== "" &&
                  !item.short_text.includes(focusQuote) &&
                  item.long_text.includes(focusQuote);
                return (
                  <tr
                    id={`position-${item.id}`}
                    key={item.id}
                    className={isFocused ? "focused-row" : undefined}
                    tabIndex={isFocused ? 0 : undefined}
                  >
                    <td className="oz-cell">
                      {item.oz}
                      {item.source_page != null && (
                        <span className="page-badge" title="Seite im PDF">
                          Seite {item.source_page}
                        </span>
                      )}
                    </td>
                    <td className="description-cell">
                      <strong>
                        <HighlightedText
                          text={item.short_text || "—"}
                          quote={isFocused ? focusQuote : ""}
                        />
                      </strong>
                      {item.possibly_incomplete && (
                        <span
                          className="incomplete-badge"
                          title="Die Datei ist beschädigt oder abgeschnitten; diese Position kann unvollständig sein."
                        >
                          möglicherweise unvollständig
                        </span>
                      )}
                      {item.long_text && (
                        <details open={quoteInLongText || undefined}>
                          <summary>Langtext</summary>
                          <p>
                            <HighlightedText
                              text={item.long_text}
                              quote={isFocused ? focusQuote : ""}
                            />
                          </p>
                        </details>
                      )}
                    </td>
                    <td className="number-cell">{formatDecimal(item.quantity)}</td>
                    <td>{item.unit || "—"}</td>
                    <td className="number-cell">{formatCurrency(item.unit_price)}</td>
                    <td className="number-cell">{formatCurrency(item.total_price)}</td>
                    <td>
                      <span className={`type-badge ${item.item_type}`} title={typeHint(item)}>
                        {typeLabel(item)}
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          {filteredItems.length === 0 && (
            <p className="empty-state">Keine Positionen passen zu Suche und Filtern.</p>
          )}
        </div>
      </div>
    </section>
  );
}
