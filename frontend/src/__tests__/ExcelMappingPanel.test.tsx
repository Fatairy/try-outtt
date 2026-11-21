import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ExcelMappingPanel } from "../components/ExcelMappingPanel";
import type { ExcelPreview } from "../types";
import { syntheticExcelPreview } from "./syntheticResult";

function setup(overrides: Partial<Parameters<typeof ExcelMappingPanel>[0]> = {}) {
  const handlers = {
    onChangeSheet: vi.fn(),
    onChangeHeaderRow: vi.fn(),
    onConfirm: vi.fn(),
    onCancel: vi.fn(),
  };
  const view = render(
    <ExcelMappingPanel preview={syntheticExcelPreview} busy={false} {...handlers} {...overrides} />,
  );
  return { ...handlers, ...view };
}

function select(label: string): HTMLSelectElement {
  return screen.getByLabelText(label) as HTMLSelectElement;
}

const confirmButton = () => screen.getByRole("button", { name: "Importieren und prüfen" });

describe("ExcelMappingPanel", () => {
  it("pre-fills the detected mapping, sheet and header row", () => {
    setup();
    expect(select("Tabellenblatt").value).toBe("LV");
    expect((screen.getByLabelText("Kopfzeile") as HTMLInputElement).value).toBe("3");
    expect(select("Ordnungszahl (OZ)*").value).toBe("0");
    expect(select("Kurztext*").value).toBe("1");
    expect(select("Langtext").value).toBe("2");
    expect(select("Menge").value).toBe("3");
    expect(select("Einheit").value).toBe("4");
    expect(select("Einheitspreis (EP)").value).toBe("");
    expect(select("Gesamtpreis (GP)").value).toBe("");
    expect(select("Positionsart").value).toBe("");
    expect(confirmButton()).toBeEnabled();
    expect(screen.queryByText(/nicht automatisch erkannt/)).toBeNull();
  });

  it("offers an unmapped option and the columns with letter and header", () => {
    setup();
    const options = within(select("Menge")).getAllByRole("option").map((o) => o.textContent);
    expect(options[0]).toBe("— nicht zugeordnet —");
    expect(options).toContain("Spalte B · Bezeichnung");
    expect(options).toContain("Spalte D · Menge");
    // A column without header is still selectable, by its letter only.
    expect(options).toContain("Spalte F");
  });

  it("shows the headers and up to three samples of every column from the preview", () => {
    setup();
    const table = screen.getByRole("table");
    const rowB = within(table).getByText("Bezeichnung").closest("tr") as HTMLElement;
    expect(within(rowB).getByText("B")).toBeInTheDocument();
    expect(rowB).toHaveTextContent("Erdarbeiten");
    expect(rowB).toHaveTextContent("Aushub Boden");
    const rowA = within(table).getByText("Pos.-Nr.").closest("tr") as HTMLElement;
    expect(rowA).toHaveTextContent("01.0020");
  });

  it("emits the mapping with sheet, header row and the chosen columns", async () => {
    const { onConfirm } = setup();
    await userEvent.selectOptions(select("Einheitspreis (EP)"), "5");
    await userEvent.selectOptions(select("Langtext"), "");
    await userEvent.click(confirmButton());
    expect(onConfirm).toHaveBeenCalledTimes(1);
    expect(onConfirm).toHaveBeenCalledWith({
      sheet: "LV",
      header_row: 3,
      columns: { oz: 0, short_text: 1, quantity: 3, unit: 4, unit_price: 5 },
    });
  });

  it("disables the import when a column is chosen twice and says so", async () => {
    const { onConfirm } = setup();
    await userEvent.selectOptions(select("Kurztext*"), "0");
    expect(confirmButton()).toBeDisabled();
    expect(screen.getAllByText("Spalte doppelt zugeordnet").length).toBeGreaterThanOrEqual(1);
    await userEvent.click(confirmButton());
    expect(onConfirm).not.toHaveBeenCalled();
    await userEvent.selectOptions(select("Kurztext*"), "1");
    expect(confirmButton()).toBeEnabled();
    expect(screen.queryByText("Spalte doppelt zugeordnet")).toBeNull();
  });

  it("disables the import while Ordnungszahl or Kurztext is not mapped", async () => {
    setup();
    await userEvent.selectOptions(select("Ordnungszahl (OZ)*"), "");
    expect(confirmButton()).toBeDisabled();
    expect(screen.getByText(/Ordnungszahl \(OZ\) und Kurztext müssen zugeordnet sein/)).toBeInTheDocument();
    await userEvent.selectOptions(select("Ordnungszahl (OZ)*"), "0");
    await userEvent.selectOptions(select("Kurztext*"), "");
    expect(confirmButton()).toBeDisabled();
  });

  it("tells the user when nothing was detected automatically and starts unmapped", () => {
    const undetected: ExcelPreview = {
      ...syntheticExcelPreview,
      mapping: { sheet: "LV", header_row: 1, columns: {} },
      missing_required: ["oz", "short_text"],
      detected: false,
    };
    setup({ preview: undetected });
    expect(
      screen.getByText("Spalten konnten nicht automatisch erkannt werden – bitte zuordnen."),
    ).toBeInTheDocument();
    expect(select("Ordnungszahl (OZ)*").value).toBe("");
    expect(confirmButton()).toBeDisabled();
  });

  it("prefers an initial mapping (correcting an earlier import) over the detection", () => {
    setup({
      initialMapping: {
        sheet: "LV",
        header_row: 3,
        columns: { oz: 0, short_text: 2, long_text: 1 },
      },
    });
    expect(select("Kurztext*").value).toBe("2");
    expect(select("Langtext").value).toBe("1");
    expect(select("Menge").value).toBe("");
  });

  it("reports a sheet change and a committed header row change", async () => {
    const { onChangeSheet, onChangeHeaderRow } = setup();
    await userEvent.selectOptions(select("Tabellenblatt"), "Deckblatt");
    expect(onChangeSheet).toHaveBeenCalledWith("Deckblatt");

    const input = screen.getByLabelText("Kopfzeile");
    await userEvent.clear(input);
    await userEvent.type(input, "5");
    expect(onChangeHeaderRow).not.toHaveBeenCalled();
    await userEvent.tab();
    expect(onChangeHeaderRow).toHaveBeenCalledTimes(1);
    expect(onChangeHeaderRow).toHaveBeenCalledWith(5);
  });

  it("commits the header row with Enter and ignores values below 1", async () => {
    const { onChangeHeaderRow } = setup();
    const input = screen.getByLabelText("Kopfzeile");
    await userEvent.clear(input);
    await userEvent.type(input, "0{Enter}");
    expect(onChangeHeaderRow).not.toHaveBeenCalled();
    await userEvent.clear(input);
    await userEvent.type(input, "2{Enter}");
    expect(onChangeHeaderRow).toHaveBeenCalledWith(2);
  });

  it("resets the selection when a new preview arrives", () => {
    const { rerender, onChangeSheet, onChangeHeaderRow, onConfirm, onCancel } = setup();
    const other: ExcelPreview = {
      ...syntheticExcelPreview,
      mapping: { sheet: "Deckblatt", header_row: 1, columns: { oz: 1, short_text: 0 } },
    };
    rerender(
      <ExcelMappingPanel
        preview={other}
        busy={false}
        onChangeSheet={onChangeSheet}
        onChangeHeaderRow={onChangeHeaderRow}
        onConfirm={onConfirm}
        onCancel={onCancel}
      />,
    );
    expect(select("Tabellenblatt").value).toBe("Deckblatt");
    expect(select("Ordnungszahl (OZ)*").value).toBe("1");
    expect(select("Kurztext*").value).toBe("0");
  });

  it("is locked while busy", () => {
    setup({ busy: true });
    expect(screen.getByRole("button", { name: /Wird importiert/ })).toBeDisabled();
    expect(select("Menge")).toBeDisabled();
    expect(select("Tabellenblatt")).toBeDisabled();
  });

  it("cancels", async () => {
    const { onCancel } = setup();
    await userEvent.click(screen.getByRole("button", { name: "Abbrechen" }));
    expect(onCancel).toHaveBeenCalledTimes(1);
  });
});
