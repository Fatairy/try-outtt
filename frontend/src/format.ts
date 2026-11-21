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
