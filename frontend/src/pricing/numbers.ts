/**
 * Exact German number handling for pricing inputs (no binary floating point).
 * "1.234,5" -> "1234.5"; "," is the decimal separator, "." only a thousands separator.
 */

const grouped = /^-?\d{1,3}(\.\d{3})+(,\d+)?$/;
const plain = /^-?\d+(,\d+)?$/;

/** German text -> canonical decimal string ("1234.5"), or null if not a valid German number. */
export function parseGermanNumber(text: string): string | null {
  const trimmed = text.trim().replace(/\s/g, "");
  if (trimmed === "") return null;
  let normalized: string;
  if (grouped.test(trimmed)) normalized = trimmed.replace(/\./g, "");
  else if (plain.test(trimmed)) normalized = trimmed;
  else return null;
  const [rawInt, fraction = ""] = normalized.replace(",", ".").split(".");
  const negative = rawInt.startsWith("-");
  const intPart = rawInt.replace("-", "").replace(/^0+(?=\d)/, "");
  const fracPart = fraction.replace(/0+$/, "");
  const result = fracPart ? `${intPart}.${fracPart}` : intPart;
  return negative && result !== "0" ? `-${result}` : result;
}

/** Shifts the decimal point of a canonical decimal string by `places` (negative = divide). */
export function shiftDecimal(value: string, places: number): string {
  const negative = value.startsWith("-");
  const [intRaw, fracRaw = ""] = value.replace("-", "").split(".");
  let digits = intRaw + fracRaw;
  let point = intRaw.length + places;
  if (point < 0) {
    digits = "0".repeat(-point) + digits;
    point = 0;
  }
  if (point > digits.length) digits = digits + "0".repeat(point - digits.length);
  const intPart = (digits.slice(0, point) || "0").replace(/^0+(?=\d)/, "");
  const fracPart = digits.slice(point).replace(/0+$/, "");
  const result = fracPart ? `${intPart}.${fracPart}` : intPart;
  return negative && result !== "0" ? `-${result}` : result;
}

/** "3,5" (percent) -> "0.035". Null for invalid text, more than 4 integer or 4 decimal digits. */
export function percentToFraction(text: string): string | null {
  const value = parseGermanNumber(text);
  if (value === null) return null;
  const [intPart, fraction = ""] = value.replace("-", "").split(".");
  if (intPart.length > 4 || fraction.length > 4) return null;
  return shiftDecimal(value, -2);
}

/** "0.035" -> "3,5" for display in an input (German, no rounding noise). */
export function fractionToPercentText(fraction: string): string {
  return shiftDecimal(fraction, 2).replace(".", ",");
}

/** Canonical decimal -> German input text without grouping ("1234.5" -> "1234,5"). */
export function toGermanInput(value: string | null | undefined): string {
  return value === null || value === undefined ? "" : value.replace(".", ",");
}
