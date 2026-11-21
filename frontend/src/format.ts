import type { ExcelField, Project } from "./types";

export function formatDecimal(value: string | null, maximumFractionDigits = 3): string {
  if (value === null) return "—";
  const numeric = Number(value);
  if (!Number.isFinite(numeric)) return "—";
  return new Intl.NumberFormat("de-DE", { maximumFractionDigits }).format(numeric);
}

export function formatCurrency(value: string | null): string {
  if (value === null) return "—";
  const numeric = Number(value);
  if (!Number.isFinite(numeric)) return "—";
  return new Intl.NumberFormat("de-DE", {
    style: "currency",
    currency: "EUR",
  }).format(numeric);
}

export function formatPercent(value: string | null): string {
  if (value === null) return "—";
  return `${formatDecimal(value, 2)} %`;
}

export const severityLabels = {
  high: "Hoch",
  medium: "Mittel",
  low: "Niedrig",
} as const;

export const itemTypeLabels = {
  normal: "Normal",
  contingency: "Bedarfsposition",
  alternative: "Wahlposition",
} as const;

/** "83" -> "X83"; anything that is not a plain phase number is shown unchanged. */
export function formatExchangePhase(phase: string | null): string {
  if (!phase) return "GAEB DA XML";
  return /^\d+$/.test(phase) ? `GAEB DA XML · X${phase}` : `GAEB DA XML · ${phase}`;
}

/** Target fields of the Excel column mapping in display order, with the German UI names. */
export const excelFields: { field: ExcelField; label: string; required: boolean }[] = [
  { field: "oz", label: "Ordnungszahl (OZ)", required: true },
  { field: "short_text", label: "Kurztext", required: true },
  { field: "long_text", label: "Langtext", required: false },
  { field: "quantity", label: "Menge", required: false },
  { field: "unit", label: "Einheit", required: false },
  { field: "unit_price", label: "Einheitspreis (EP)", required: false },
  { field: "total_price", label: "Gesamtpreis (GP)", required: false },
  { field: "item_type", label: "Positionsart", required: false },
];

/** "86" -> "GAEB 90 · D86"; without a phase just "GAEB 90". */
export function formatGaeb90Phase(phase: string | null): string {
  if (!phase) return "GAEB 90";
  return /^\d+$/.test(phase) ? `GAEB 90 · D${phase}` : `GAEB 90 · ${phase}`;
}

/** "Excel · Blatt „LV“", "GAEB 90 · D86", "PDF (unsicher)" or the exchange phase for GAEB XML. */
export function formatSource(project: Project): string {
  if (project.source_format === "pdf") return "PDF (unsicher)";
  if (project.source_format === "gaeb90") return formatGaeb90Phase(project.exchange_phase);
  if (project.source_format === "excel" && project.excel_mapping) {
    return `Excel · Blatt „${project.excel_mapping.sheet}“`;
  }
  if (project.source_format === "excel") return "Excel";
  return formatExchangePhase(project.exchange_phase);
}
