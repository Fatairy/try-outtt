import { describe, expect, it } from "vitest";
import {
  excelFields,
  formatCurrency,
  formatDecimal,
  formatExchangePhase,
  formatPercent,
  formatSource,
} from "../format";
import type { Project } from "../types";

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

describe("formatSource for PDF", () => {
  it("marks the PDF import as uncertain", () => {
    const pdf: Project = {
      id: "p",
      filename: "lv.pdf",
      exchange_phase: null,
      source_format: "pdf",
      source_sha256: "0".repeat(64),
      created_at: "2026-01-01T00:00:00Z",
      import_log: {
        title_count: 0,
        item_count: 0,
        total_amount: null,
        total_status: "unpriced",
        unreadable: [],
        warnings: [],
      },
      preliminary_remarks: [],
    };
    expect(formatSource(pdf)).toBe("PDF (unsicher)");
  });
});

describe("formatSource", () => {
  const base: Project = {
    id: "p",
    filename: "x",
    exchange_phase: "83",
    source_sha256: "0",
    created_at: "2026-01-01T00:00:00Z",
    import_log: {
      title_count: 0,
      item_count: 0,
      total_amount: null,
      total_status: "unpriced",
      unreadable: [],
      warnings: [],
    },
    preliminary_remarks: [],
  };

  it("shows the exchange phase for GAEB XML, also for projects without the new field", () => {
    expect(formatSource(base)).toBe("GAEB DA XML · X83");
    expect(formatSource({ ...base, source_format: "gaeb_xml" })).toBe("GAEB DA XML · X83");
  });

  it("shows GAEB 90 with its phase, or without a phase", () => {
    const gaeb90: Project = { ...base, exchange_phase: "86", source_format: "gaeb90" };
    expect(formatSource(gaeb90)).toBe("GAEB 90 · D86");
    expect(formatSource({ ...gaeb90, exchange_phase: "84" })).toBe("GAEB 90 · D84");
    expect(formatSource({ ...gaeb90, exchange_phase: null })).toBe("GAEB 90");
    expect(formatSource({ ...gaeb90, exchange_phase: "" })).toBe("GAEB 90");
  });

  it("shows the sheet for Excel projects", () => {
    const excel: Project = {
      ...base,
      exchange_phase: null,
      source_format: "excel",
      excel_mapping: { sheet: "LV", header_row: 3, columns: { oz: 0, short_text: 1 } },
    };
    expect(formatSource(excel)).toBe("Excel · Blatt „LV“");
    expect(formatSource({ ...excel, excel_mapping: null })).toBe("Excel");
  });

  it("lists the eight mapping fields with Ordnungszahl and Kurztext as required", () => {
    expect(excelFields.map((entry) => entry.field)).toEqual([
      "oz",
      "short_text",
      "long_text",
      "quantity",
      "unit",
      "unit_price",
      "total_price",
      "item_type",
    ]);
    expect(excelFields.filter((entry) => entry.required).map((entry) => entry.field)).toEqual([
      "oz",
      "short_text",
    ]);
  });
});
