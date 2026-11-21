import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { isExcelFile, previewExcel, uploadBoq } from "../api";
import type { ExcelMapping } from "../types";

const fetchMock = vi.fn();

beforeEach(() => {
  fetchMock.mockReset();
  fetchMock.mockResolvedValue(new Response("{}", { status: 200 }));
  vi.stubGlobal("fetch", fetchMock);
});

afterEach(() => {
  vi.unstubAllGlobals();
});

const mapping: ExcelMapping = {
  sheet: "LV",
  header_row: 3,
  columns: { oz: 0, short_text: 1, quantity: 3 },
};

describe("uploadBoq", () => {
  it("sends the mapping as a JSON form field when one is given", async () => {
    const file = new File(["x"], "lv.xlsx");
    await uploadBoq(file, mapping);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/projects");
    expect(init.method).toBe("POST");
    const body = init.body as FormData;
    expect(body.get("file")).toBeInstanceOf(File);
    expect(JSON.parse(body.get("mapping") as string)).toEqual(mapping);
  });

  it("sends no mapping field without a mapping", async () => {
    await uploadBoq(new File(["<GAEB/>"], "lv.x83"));
    const body = (fetchMock.mock.calls[0] as [string, RequestInit])[1].body as FormData;
    expect(body.has("mapping")).toBe(false);
  });
});

describe("previewExcel", () => {
  it("posts the file to /api/excel/preview without optional fields by default", async () => {
    await previewExcel(new File(["x"], "lv.xlsx"));
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/excel/preview");
    expect(init.method).toBe("POST");
    const body = init.body as FormData;
    expect(body.get("file")).toBeInstanceOf(File);
    expect(body.has("sheet")).toBe(false);
    expect(body.has("header_row")).toBe(false);
  });

  it("adds sheet and header row when given", async () => {
    await previewExcel(new File(["x"], "lv.xlsx"), "Blatt 2", 5);
    const body = (fetchMock.mock.calls[0] as [string, RequestInit])[1].body as FormData;
    expect(body.get("sheet")).toBe("Blatt 2");
    expect(body.get("header_row")).toBe("5");
  });

  it("throws the German detail of an error response", async () => {
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify({ detail: "Die Datei „x.xlsx“ ist leer." }), { status: 422 }),
    );
    await expect(previewExcel(new File([], "x.xlsx"))).rejects.toThrow("Die Datei „x.xlsx“ ist leer.");
  });
});

describe("isExcelFile", () => {
  it("recognizes .xlsx and .xlsm in any case", () => {
    for (const name of ["a.xlsx", "A.XLSX", "b.xlsm", "c.d.XlsM"]) {
      expect(isExcelFile(name)).toBe(true);
    }
    for (const name of ["a.xls", "a.csv", "a.x83", "a.xlsx.txt", "xlsx"]) {
      expect(isExcelFile(name)).toBe(false);
    }
  });
});
