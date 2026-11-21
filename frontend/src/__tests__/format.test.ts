import { describe, expect, it } from "vitest";
import {
  formatCurrency,
  formatDecimal,
  formatExchangePhase,
  formatPercent,
} from "../format";

describe("format", () => {
  it("formats numbers with German separators", () => {
    expect(formatDecimal("1234.56", 2)).toBe("1.234,56");
    expect(formatDecimal("1234567.5", 2)).toBe("1.234.567,5");
    expect(formatDecimal("1.000")).toBe("1");
    expect(formatDecimal("0")).toBe("0");
  });

  it("formats amounts in euros", () => {
    expect(formatCurrency("1234.56")).toBe("1.234,56\u00a0€");
    expect(formatCurrency("0")).toBe("0,00\u00a0€");
  });

  it("formats percentages", () => {
    expect(formatPercent("4.36")).toBe("4,36 %");
  });

  it("shows unknown values as a dash and never as zero", () => {
    expect(formatDecimal(null)).toBe("—");
    expect(formatCurrency(null)).toBe("—");
    expect(formatPercent(null)).toBe("—");
    expect(formatDecimal("abc")).toBe("—");
  });

  it("labels the exchange phase", () => {
    expect(formatExchangePhase("83")).toBe("GAEB DA XML · X83");
    expect(formatExchangePhase("X84")).toBe("GAEB DA XML · X84");
    expect(formatExchangePhase(null)).toBe("GAEB DA XML");
  });
});
