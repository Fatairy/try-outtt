/**
 * Shared helpers for the analysis charts. Values arrive as decimal strings; they are
 * parsed to numbers for geometry only. Every label shown to the user is formatted from
 * the original string (or from a difference computed here in code), never from the model.
 */
import { useId } from "react";
import { formatDecimal, type Dec } from "../api";

/** Parses a decimal string; null/blank/invalid stay null (= unknown, never 0). */
export function num(value: Dec | null | undefined): number | null {
  if (value === null || value === undefined || value === "") return null;
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : null;
}

export function clamp01(t: number): number {
  return Math.min(1, Math.max(0, t));
}

/** Number -> decimal string with two places, for formatEuro. */
export function toDec(value: number): Dec {
  return value.toFixed(2);
}

/** Fraction (0.234) -> German percent text ("23"). */
export function formatPercent(fraction: number, places = 0): string {
  return formatDecimal((fraction * 100).toFixed(places + 2), places);
}

/**
 * Cool -> warm diverging ramp (blue, neutral gray, red) for risk magnitude.
 * Poles from the reference palette (categorical blue #2a78d6 / red #e34948), gray midpoint.
 */
const STOPS: [number, number, number][] = [
  [0x2a, 0x78, 0xd6],
  [0x9f, 0x9c, 0x93],
  [0xe3, 0x49, 0x48],
];

export function riskColor(t: number): string {
  const x = clamp01(t) * (STOPS.length - 1);
  const i = Math.min(STOPS.length - 2, Math.floor(x));
  const f = x - i;
  const [a, b] = [STOPS[i], STOPS[i + 1]];
  const channel = (k: number) => Math.round(a[k] + (b[k] - a[k]) * f).toString(16).padStart(2, "0");
  return `#${channel(0)}${channel(1)}${channel(2)}`;
}

/** Relative gap (high - low) / fair; null when unknown or fair is not positive. */
export function relativeGap(low: number | null, high: number | null, fair: number | null): number | null {
  if (low === null || high === null || fair === null || fair <= 0) return null;
  return Math.max(0, high - low) / fair;
}

/** A relative gap of this size or more renders fully warm. */
export const WARM_GAP = 0.5;

export const SIDE_LABELS: Record<string, string> = { seller: "Bieter", buyer: "Auftraggeber", both: "beide" };

export const COMPONENT_LABELS: Record<string, string> = {
  material: "Material",
  manpower: "Lohn",
  logistics: "Logistik",
  inflation: "Preissteigerung",
};

export const COMPONENT_ORDER = ["material", "manpower", "logistics", "inflation"] as const;

const LEVER_DETAILS: Record<string, string> = {
  anchor: "Preis",
  waste: "Verschnitt",
  hours: "Stunden",
  rate: "Stundensatz",
  transport: "Transport",
  equipment: "Geräte",
};

/** "material:0:anchor" -> "Material 1 (Preis)", "manpower:hours" -> "Lohn (Stunden)". */
export function leverLabel(leverId: string): string {
  const parts = leverId.split(":");
  const component = COMPONENT_LABELS[parts[0]] ?? parts[0];
  const index = parts.length === 3 && /^\d+$/.test(parts[1]) ? ` ${Number(parts[1]) + 1}` : "";
  const detail = LEVER_DETAILS[parts[parts.length - 1]];
  return `${component}${index}${detail ? ` (${detail})` : ""}`;
}

/** Id usable inside url(#...) references. */
export function useSafeId(prefix: string): string {
  return `${prefix}-${useId().replace(/[^a-zA-Z0-9_-]/g, "")}`;
}

export function prefersReducedMotion(): boolean {
  return (
    typeof window !== "undefined" &&
    typeof window.matchMedia === "function" &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches
  );
}
