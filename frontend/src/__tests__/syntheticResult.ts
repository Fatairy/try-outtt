// SYNTHETIC TEST DATA - not real BoQ data. Used only by the tests in this directory.
import type { AnalysisResult, ExcelPreview, Finding, Item } from "../types";

function item(partial: Partial<Item> & Pick<Item, "id" | "oz" | "node_id" | "short_text">): Item {
  return {
    long_text: "",
    quantity: "1",
    unit: "m",
    unit_price: null,
    total_price: null,
    item_type: "normal",
    in_total: true,
    source_id: null,
    source_line: null,
    ...partial,
  };
}

function finding(
  partial: Partial<Finding> & Pick<Finding, "id" | "check_id" | "severity" | "item_ids" | "quote">,
): Finding {
  return {
    source: "rule",
    category: "error",
    item_numbers: partial.item_ids,
    reasoning: `Begruendung ${partial.id}`,
    value_share: null,
    action: "bidder_question",
    confidence: null,
    ...partial,
  };
}

export const syntheticResult: AnalysisResult = {
  project: {
    id: "synthetic-project",
    filename: "synthetisch.x83",
    exchange_phase: "83",
    source_sha256: "0".repeat(64),
    created_at: "2026-01-01T00:00:00Z",
    import_log: {
      title_count: 3,
      item_count: 5,
      total_amount: null,
      total_status: "unpriced",
      unreadable: [],
      warnings: [{ line: null, item_number: null, message: "Synthetische Warnung zum Import." }],
    },
    preliminary_remarks: ["Synthetische Vorbemerkung zum gesamten LV."],
  },
  nodes: [
    {
      id: "01",
      parent_id: null,
      kind: "title",
      name: "Erdarbeiten",
      preliminary_remarks: ["Synthetische Vorbemerkung zum Titel Erdarbeiten."],
      total_price: null,
      source_id: "c1",
      source_line: null,
    },
    {
      id: "01.01",
      parent_id: "01",
      kind: "subtitle",
      name: "Aushub",
      preliminary_remarks: [],
      total_price: null,
      source_id: "c2",
      source_line: null,
    },
    {
      id: "02",
      parent_id: null,
      kind: "title",
      name: "Entwaesserung",
      preliminary_remarks: [],
      total_price: null,
      source_id: "c3",
      source_line: null,
    },
  ],
  items: [
    item({
      id: "01.0010",
      oz: "01.0010",
      node_id: "01",
      short_text: "Baustelle einrichten",
      long_text: "Baustelle einrichten und raeumen\nZweite Zeile",
      unit: "psch",
    }),
    item({
      id: "01.01.0010",
      oz: "01.01.0010",
      node_id: "01.01",
      short_text: "Aushub Boden",
      quantity: "0",
      unit: "m3",
    }),
    item({ id: "02.0010", oz: "02.0010", node_id: "02", short_text: "Rohr DN 800", quantity: "1234.5" }),
    item({
      id: "02.0020",
      oz: "02.0020",
      node_id: "02",
      short_text: "Stundenlohn Facharbeiter",
      unit: "Std",
      item_type: "contingency",
      in_total: false,
    }),
    item({
      id: "02.0030",
      oz: "02.0030",
      node_id: "02",
      short_text: "Wahlposition Schacht",
      item_type: "alternative",
    }),
  ],
  findings: [
    finding({
      id: "f1",
      check_id: "R01",
      severity: "high",
      item_ids: ["01.01.0010"],
      quote: "Aushub Boden",
    }),
    finding({
      id: "f2",
      check_id: "R02",
      severity: "low",
      item_ids: ["02.0020"],
      quote: "Stundenlohn Facharbeiter",
    }),
    finding({
      id: "f3",
      check_id: "R03",
      severity: "medium",
      item_ids: ["02.0010"],
      quote: "Rohr DN 800",
      value_share: "12.5",
    }),
    finding({
      id: "f4",
      check_id: "L01",
      severity: "medium",
      item_ids: ["01.0010"],
      quote: "Baustelle einrichten",
      source: "model",
      category: "risk",
    }),
    finding({
      id: "f5",
      check_id: "N01",
      severity: "high",
      item_ids: ["02.0010"],
      quote: "Text der nicht in der Position steht",
      source: "model",
      category: "change_order",
    }),
  ],
  reviews: {},
};

// Synthetic findings of the milestone-2 rules, kept apart from `syntheticResult` so that the
// counts in the older tests stay valid. They refer to items of `syntheticResult`.
export const syntheticDuplicateFinding: Finding = finding({
  id: "f6",
  check_id: "R07",
  severity: "low",
  item_ids: ["02.0010", "02.0030"],
  item_numbers: ["02.0010", "02.0030"],
  quote: "Rohr DN 800",
});

export const syntheticLumpSumFinding: Finding = finding({
  id: "f7",
  check_id: "R10",
  severity: "high",
  item_ids: ["01.0010"],
  quote: "Baustelle einrichten",
  category: "risk",
  value_share: "53.05",
});

// Synthetic Excel preview: a cover sheet and an LV sheet whose header is in row 3.
export const syntheticExcelPreview: ExcelPreview = {
  filename: "synthetisch.xlsx",
  sheets: ["Deckblatt", "LV"],
  mapping: {
    sheet: "LV",
    header_row: 3,
    columns: { oz: 0, short_text: 1, long_text: 2, quantity: 3, unit: 4 },
  },
  columns: [
    { index: 0, letter: "A", header: "Pos.-Nr.", samples: ["01", "01.0010", "01.0020"] },
    { index: 1, letter: "B", header: "Bezeichnung", samples: ["Erdarbeiten", "Aushub Boden"] },
    { index: 2, letter: "C", header: "Langtext", samples: ["Boden lösen und laden"] },
    { index: 3, letter: "D", header: "Menge", samples: ["12", "5,5"] },
    { index: 4, letter: "E", header: "ME", samples: ["m3"] },
    { index: 5, letter: "F", header: "", samples: ["frei"] },
  ],
  missing_required: [],
  detected: true,
};

export const syntheticExcelResult: AnalysisResult = {
  ...syntheticResult,
  project: {
    ...syntheticResult.project,
    id: "synthetic-excel-project",
    filename: "synthetisch.xlsx",
    exchange_phase: null,
    source_format: "excel",
    excel_mapping: syntheticExcelPreview.mapping,
  },
};

// SYNTHETIC PDF import: the same synthetic items with page numbers, marked uncertain ("unsicher").
export const syntheticPdfResult: AnalysisResult = {
  ...syntheticResult,
  project: {
    ...syntheticResult.project,
    id: "synthetic-pdf-project",
    filename: "synthetisch.pdf",
    exchange_phase: null,
    source_format: "pdf",
    import_log: {
      ...syntheticResult.project.import_log,
      uncertain: true,
      unreadable: [
        { page: 3, line: 12, item_number: null, message: "Synthetische nicht lesbare Zeile." },
        { page: 5, line: null, item_number: null, message: "Synthetische nicht lesbare Seite." },
      ],
      warnings: [
        {
          page: null,
          line: null,
          item_number: null,
          message: "Synthetischer Hinweis: Die Struktur wurde regelbasiert erkannt.",
        },
      ],
    },
  },
  items: syntheticResult.items.map((entry, index) => ({ ...entry, source_page: index + 1 })),
  findings: syntheticResult.findings.map((entry) => ({ ...entry, uncertain: true })),
};

/**
 * SYNTHETIC: `count` generated findings for the pagination tests (not real BoQ data). They refer
 * to items of `syntheticResult`; severities cycle high, medium, low, so a third of them is high.
 */
export function syntheticManyFindings(count: number): Finding[] {
  const itemIds = syntheticResult.items.map((entry) => entry.id);
  const severities = ["high", "medium", "low"] as const;
  return Array.from({ length: count }, (_, index) => {
    const number = String(index + 1).padStart(4, "0");
    const itemId = itemIds[index % itemIds.length];
    return finding({
      id: `m${number}`,
      check_id: "R07",
      severity: severities[index % severities.length],
      item_ids: [itemId],
      quote: `Synthetischer Befund ${number}`,
      reasoning: `Synthetische Begruendung ${number}`,
    });
  });
}
