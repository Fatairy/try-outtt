import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import {
  syntheticExcelPreview,
  syntheticExcelResult,
  syntheticPdfResult,
  syntheticResult,
} from "./syntheticResult";

const fetchMock = vi.fn();
const FILE_LABEL = "GAEB-, GAEB-90-, Excel- oder PDF-Datei auswählen";
const EXCEL_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

async function upload(name: string) {
  const input = screen.getByLabelText(FILE_LABEL) as HTMLInputElement;
  await userEvent.upload(input, new File(["<GAEB/>"], name, { type: "application/xml" }));
  await userEvent.click(screen.getByRole("button", { name: "Importieren und prüfen" }));
}

async function importSyntheticResult() {
  fetchMock.mockResolvedValueOnce(jsonResponse(syntheticResult));
  render(<App />);
  await upload("synthetisch.x83");
  await screen.findByText("synthetisch.x83");
}

function metric(label: string): HTMLElement {
  return screen.getByText(label).closest(".metric") as HTMLElement;
}

function findingCard(reasoningId: string): HTMLElement {
  const card = screen
    .getAllByRole("article")
    .find((candidate) => candidate.textContent?.includes(`Begruendung ${reasoningId}`));
  if (!card) throw new Error(`Befund ${reasoningId} nicht gefunden`);
  return card;
}

beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("App", () => {
  it("starts with the upload form and no placeholder results", () => {
    render(<App />);
    expect(screen.getByRole("button", { name: "Importieren und prüfen" })).toBeDisabled();
    expect(screen.queryByText("Leistungsverzeichnis eingelesen")).toBeNull();
    expect(screen.queryAllByRole("article")).toHaveLength(0);
  });

  it("names the rule range R01–R10 in the header and while importing", async () => {
    let resolveUpload: (response: Response) => void = () => {};
    fetchMock.mockReturnValueOnce(new Promise<Response>((resolve) => (resolveUpload = resolve)));
    render(<App />);
    expect(screen.getByText("Lokal · Regeln R01–R10")).toBeInTheDocument();
    await upload("langsam.x83");
    expect(
      await screen.findByText("Das LV wird eingelesen; anschließend laufen R01–R10 automatisch."),
    ).toBeInTheDocument();
    resolveUpload(jsonResponse(syntheticResult));
    await screen.findByText("synthetisch.x83");
  });

  it("uploads the file as multipart form data to /api/projects", async () => {
    await importSyntheticResult();
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/projects");
    expect(init.method).toBe("POST");
    expect((init.body as FormData).get("file")).toBeInstanceOf(File);
  });

  it("shows the import log, the findings and the BoQ tree", async () => {
    await importSyntheticResult();

    expect(metric("Positionen")).toHaveTextContent("5");
    expect(metric("Titel und Untertitel")).toHaveTextContent("3");
    expect(metric("LV-Summe")).toHaveTextContent("nicht bepreist");
    expect(metric("LV-Summe")).not.toHaveTextContent("0,00");
    expect(screen.getByText("GAEB DA XML · X83")).toBeInTheDocument();
    expect(screen.getByText("Synthetische Warnung zum Import.")).toBeInTheDocument();
    expect(screen.getByText(/Vorbemerkungen zum Leistungsverzeichnis \(1\)/)).toBeInTheDocument();

    expect(screen.getAllByRole("article")).toHaveLength(5);
    expect(screen.getByText("5 von 5 Befunden")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: /^Leistungsverzeichnis/ }));
    const tree = screen.getByText("Struktur").closest("aside") as HTMLElement;
    expect(within(tree).getByRole("button", { name: /Erdarbeiten/ })).toBeInTheDocument();
    expect(within(tree).getByRole("button", { name: /Aushub/ })).toBeInTheDocument();
    expect(within(tree).getByRole("button", { name: /Entwaesserung/ })).toBeInTheDocument();
    expect(screen.getByText("5 von 5 Positionen")).toBeInTheDocument();
    expect(screen.getByText("Bedarfsposition · ohne GB")).toBeInTheDocument();
    // The filter select offers the same words as options, so the badge is addressed by its class.
    expect(screen.getByText("Wahlposition", { selector: ".type-badge" })).toBeInTheDocument();
    expect(screen.getByText("1.234,5")).toBeInTheDocument();
  });

  it("marks a complete import as abgeschlossen", async () => {
    await importSyntheticResult();
    const badge = screen.getByText("Import abgeschlossen");
    expect(badge).toHaveClass("status-badge", "success");
    expect(screen.queryByText("Import unvollständig")).toBeNull();
  });

  it("marks a partial import as unvollständig and lists the damaged passage", async () => {
    const damaged = {
      ...syntheticResult,
      project: {
        ...syntheticResult.project,
        import_log: {
          ...syntheticResult.project.import_log,
          unreadable: [
            {
              line: null,
              item_number: null,
              message: "Die Datei ist beschädigt oder abgeschnitten. Synthetischer Hinweis.",
            },
          ],
        },
      },
    };
    fetchMock.mockResolvedValueOnce(jsonResponse(damaged));
    render(<App />);
    await upload("abgeschnitten.x83");
    const badge = await screen.findByText("Import unvollständig");
    expect(badge).toHaveClass("status-badge", "warning");
    expect(screen.queryByText("Import abgeschlossen")).toBeNull();
    expect(screen.getByText(/Nicht lesbare Stellen \(1\)/)).toBeInTheDocument();
    expect(screen.getByText(/Die Datei ist beschädigt oder abgeschnitten/)).toBeInTheDocument();
  });

  it("filters the tree by title, shows its Vorbemerkungen and searches the table", async () => {
    await importSyntheticResult();
    await userEvent.click(screen.getByRole("button", { name: /^Leistungsverzeichnis/ }));

    const tree = screen.getByText("Struktur").closest("aside") as HTMLElement;
    await userEvent.click(within(tree).getByRole("button", { name: /Erdarbeiten/ }));
    expect(screen.getByText("2 von 5 Positionen")).toBeInTheDocument();
    expect(
      screen.getByText("Synthetische Vorbemerkung zum Titel Erdarbeiten."),
    ).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Alle Titel" }));
    await userEvent.type(screen.getByRole("searchbox"), "Rohr");
    expect(screen.getByText("1 von 5 Positionen")).toBeInTheDocument();
  });

  it("filters the table by Positionsart (F1.8)", async () => {
    const [normal, , , contingency] = syntheticResult.items;
    fetchMock.mockResolvedValueOnce(
      jsonResponse({ ...syntheticResult, items: [normal, contingency], findings: [] }),
    );
    render(<App />);
    await upload("zwei.x83");
    await screen.findByText("synthetisch.x83");
    await userEvent.click(screen.getByRole("button", { name: /^Leistungsverzeichnis/ }));
    expect(screen.getByText("2 von 2 Positionen")).toBeInTheDocument();

    await userEvent.selectOptions(screen.getByLabelText("Positionsart"), "Bedarfsposition");
    expect(screen.getByText("1 von 2 Positionen")).toBeInTheDocument();
    expect(document.getElementById("position-02.0020")).not.toBeNull();
    expect(document.getElementById("position-01.0010")).toBeNull();

    await userEvent.selectOptions(screen.getByLabelText("Positionsart"), "Alle");
    expect(screen.getByText("2 von 2 Positionen")).toBeInTheDocument();
  });

  it("offers the item types and combines Positionsart with title filter and search", async () => {
    await importSyntheticResult();
    await userEvent.click(screen.getByRole("button", { name: /^Leistungsverzeichnis/ }));
    const select = screen.getByLabelText("Positionsart") as HTMLSelectElement;
    expect(Array.from(select.options).map((option) => option.textContent)).toEqual([
      "Alle",
      "Normal",
      "Bedarfsposition",
      "Wahlposition",
    ]);

    await userEvent.selectOptions(select, "Normal");
    expect(screen.getByText("3 von 5 Positionen")).toBeInTheDocument();

    const tree = screen.getByText("Struktur").closest("aside") as HTMLElement;
    await userEvent.click(within(tree).getByRole("button", { name: /Entwaesserung/ }));
    expect(screen.getByText("1 von 5 Positionen")).toBeInTheDocument();
    expect(document.getElementById("position-02.0010")).not.toBeNull();

    await userEvent.type(screen.getByRole("searchbox"), "Schacht");
    expect(screen.getByText("0 von 5 Positionen")).toBeInTheDocument();
    expect(screen.getByText("Keine Positionen passen zu Suche und Filtern.")).toBeInTheDocument();

    await userEvent.selectOptions(select, "Wahlposition");
    expect(screen.getByText("1 von 5 Positionen")).toBeInTheDocument();
    expect(document.getElementById("position-02.0030")).not.toBeNull();
  });

  it("jumps from a finding to the item and highlights the quote", async () => {
    await importSyntheticResult();
    await userEvent.click(
      within(findingCard("f1")).getByRole("button", { name: /Position und Textstelle anzeigen/ }),
    );

    const marks = document.querySelectorAll("mark");
    expect(marks).toHaveLength(1);
    expect(marks[0]).toHaveTextContent("Aushub Boden");
    const row = document.getElementById("position-01.01.0010");
    expect(row).toHaveClass("focused-row");
    expect(row).toContainElement(marks[0] as HTMLElement);
  });

  it("shows the plain item when the quote is not found", async () => {
    await importSyntheticResult();
    await userEvent.click(
      within(findingCard("f5")).getByRole("button", { name: /Position und Textstelle anzeigen/ }),
    );
    expect(document.querySelectorAll("mark")).toHaveLength(0);
    expect(document.getElementById("position-02.0010")).toHaveClass("focused-row");
    expect(screen.getByText("Rohr DN 800")).toBeInTheDocument();
  });

  it("saves a rejection through PUT and marks the finding as Abgelehnt (F2.5)", async () => {
    await importSyntheticResult();
    const stored = { status: "rejected", comment: "", updated_at: "2026-01-01T00:00:00Z" };
    fetchMock.mockResolvedValueOnce(jsonResponse(stored));
    await userEvent.click(within(findingCard("f1")).getByRole("button", { name: "Ablehnen" }));

    await waitFor(() => expect(findingCard("f1")).toHaveClass("review-rejected"));
    const [url, init] = fetchMock.mock.calls[1] as [string, RequestInit];
    expect(url).toBe("/api/projects/synthetic-project/findings/f1/review");
    expect(init.method).toBe("PUT");
    expect(JSON.parse(init.body as string)).toEqual({ status: "rejected", comment: "" });
    expect(within(findingCard("f1")).getByText("Abgelehnt")).toBeInTheDocument();

    await userEvent.selectOptions(screen.getByLabelText("Bewertung"), "Ohne abgelehnte");
    expect(screen.getByText("4 von 5 Befunden")).toBeInTheDocument();
    expect(screen.getAllByRole("article")).toHaveLength(4);
  });

  it("keeps the previous status and shows an inline alert when saving a review fails", async () => {
    await importSyntheticResult();
    fetchMock.mockResolvedValueOnce(
      jsonResponse({ detail: "Der Befund wurde nicht gefunden." }, 404),
    );
    await userEvent.click(within(findingCard("f2")).getByRole("button", { name: "Bestätigen" }));
    expect(await within(findingCard("f2")).findByRole("alert")).toHaveTextContent(
      "Die Bewertung konnte nicht gespeichert werden.",
    );
    expect(within(findingCard("f2")).getByText("Offen")).toBeInTheDocument();
    // A failed review is no import error: the banner stays away.
    expect(screen.queryByText("Import nicht möglich")).toBeNull();
  });

  it("shows reviews that the server stored with the project", async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse({
        ...syntheticResult,
        reviews: {
          f1: { status: "rejected", comment: "bereits geklärt", updated_at: "2026-01-01T00:00:00Z" },
        },
      }),
    );
    render(<App />);
    await upload("synthetisch.x83");
    await screen.findByText("synthetisch.x83");
    expect(findingCard("f1")).toHaveClass("review-rejected");
    expect((within(findingCard("f1")).getByLabelText("Kommentar") as HTMLTextAreaElement).value).toBe(
      "bereits geklärt",
    );
  });

  it("shows the German detail of a 422 and keeps the previous result visible", async () => {
    await importSyntheticResult();
    fetchMock.mockResolvedValueOnce(
      jsonResponse({ detail: "Die Datei „kaputt.x83“ ist keine lesbare XML-Datei." }, 422),
    );
    await upload("kaputt.x83");

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Import nicht möglich");
    expect(alert).toHaveTextContent("Die Datei „kaputt.x83“ ist keine lesbare XML-Datei.");
    // The earlier analysis is still there.
    expect(screen.getByText("synthetisch.x83")).toBeInTheDocument();
    expect(screen.getAllByRole("article")).toHaveLength(5);
  });

  it("shows a 422 on the very first upload without any result", async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse({ detail: "Dieses Dateiformat wird nicht unterstützt." }, 422),
    );
    render(<App />);
    await upload("angebot.xml");
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Dieses Dateiformat wird nicht unterstützt.",
    );
    expect(screen.queryAllByRole("article")).toHaveLength(0);
    expect(screen.queryByText("Leistungsverzeichnis eingelesen")).toBeNull();
  });

  it("falls back to a German message when the server gives no detail", async () => {
    fetchMock.mockResolvedValueOnce(new Response("boom", { status: 500 }));
    render(<App />);
    await upload("x.x83");
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Die Anfrage konnte nicht verarbeitet werden.",
    );
  });

  it("shows the empty state when the upload has no findings", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ ...syntheticResult, findings: [] }));
    render(<App />);
    await upload("leer.x83");
    expect(
      await screen.findByText("Keine formalen Auffälligkeiten durch R01–R10 gefunden."),
    ).toBeInTheDocument();
  });

  it("deletes the project after confirmation", async () => {
    await importSyntheticResult();
    vi.spyOn(window, "confirm").mockReturnValue(true);
    fetchMock.mockResolvedValueOnce(new Response(null, { status: 204 }));
    await userEvent.click(screen.getByRole("button", { name: "Projekt und Upload löschen" }));
    await waitFor(() => expect(screen.queryByText("synthetisch.x83")).toBeNull());
    const [url, init] = fetchMock.mock.calls[1] as [string, RequestInit];
    expect(url).toBe("/api/projects/synthetic-project");
    expect(init.method).toBe("DELETE");
  });

  it("keeps the project when deletion is not confirmed", async () => {
    await importSyntheticResult();
    vi.spyOn(window, "confirm").mockReturnValue(false);
    await userEvent.click(screen.getByRole("button", { name: "Projekt und Upload löschen" }));
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(screen.getByText("synthetisch.x83")).toBeInTheDocument();
  });
});

describe("App with GAEB 90 import", () => {
  const gaeb90Result = {
    ...syntheticResult,
    project: {
      ...syntheticResult.project,
      filename: "LV.D86",
      exchange_phase: "86",
      source_format: "gaeb90" as const,
    },
  };

  async function uploadAs(name: string) {
    const input = screen.getByLabelText(FILE_LABEL) as HTMLInputElement;
    await userEvent.upload(input, new File(["00"], name, { type: "application/octet-stream" }));
    await userEvent.click(screen.getByRole("button", { name: "Importieren und prüfen" }));
  }

  it.each(["x.D86", "x.d84", "X.D83"])(
    "uploads %s straight to /api/projects without the Excel preview",
    async (name) => {
      fetchMock.mockResolvedValueOnce(jsonResponse(gaeb90Result));
      render(<App />);
      await uploadAs(name);
      await screen.findByText("GAEB 90 · D86");
      expect(fetchMock).toHaveBeenCalledTimes(1);
      const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
      expect(url).toBe("/api/projects");
      expect((init.body as FormData).get("file")).toBeInstanceOf(File);
      expect((init.body as FormData).get("mapping")).toBeNull();
      expect(screen.queryByRole("heading", { name: "Excel-Spalten zuordnen" })).toBeNull();
      expect(screen.getAllByRole("article")).toHaveLength(5);
    },
  );

  it("shows the German message of a refused GAEB 2000 file", async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse({ detail: "GAEB 2000 (.p8x) wird nicht unterstützt, da keine Beispieldatei vorliegt." }, 422),
    );
    render(<App />);
    // The picker offers "all files" as well, so a .p83 can still reach the server.
    const user = userEvent.setup({ applyAccept: false });
    const input = screen.getByLabelText(FILE_LABEL) as HTMLInputElement;
    await user.upload(input, new File(["00"], "x.p83", { type: "application/octet-stream" }));
    await user.click(screen.getByRole("button", { name: "Importieren und prüfen" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("GAEB 2000 (.p8x) wird nicht unterstützt");
  });

  it("marks a possibly incomplete position in the BoQ table", async () => {
    const damaged = {
      ...gaeb90Result,
      items: gaeb90Result.items.map((entry, index) =>
        index === 1 ? { ...entry, possibly_incomplete: true } : entry,
      ),
    };
    fetchMock.mockResolvedValueOnce(jsonResponse(damaged));
    render(<App />);
    await uploadAs("abgeschnitten.d86");
    await screen.findByText("GAEB 90 · D86");
    await userEvent.click(screen.getByRole("button", { name: /^Leistungsverzeichnis/ }));
    expect(screen.getAllByText("möglicherweise unvollständig")).toHaveLength(1);
  });
});

describe("App with Excel import", () => {
  async function chooseExcel(name = "lv.xlsx") {
    const input = screen.getByLabelText(FILE_LABEL) as HTMLInputElement;
    await userEvent.upload(input, new File(["xlsx"], name, { type: EXCEL_TYPE }));
    await userEvent.click(screen.getByRole("button", { name: "Importieren und prüfen" }));
  }

  const confirm = () => screen.getByRole("button", { name: "Importieren und prüfen" });

  async function importExcel() {
    fetchMock.mockResolvedValueOnce(jsonResponse(syntheticExcelPreview));
    render(<App />);
    await chooseExcel("synthetisch.xlsx");
    await screen.findByRole("heading", { name: "Excel-Spalten zuordnen" });
    fetchMock.mockResolvedValueOnce(jsonResponse(syntheticExcelResult));
    await userEvent.click(confirm());
    await screen.findByText("Excel · Blatt „LV“");
  }

  it("names Excel and PDF in the upload form and in the footer", () => {
    render(<App />);
    expect(
      screen.getByText("Schritt 1 · GAEB DA XML, GAEB 90, Excel oder PDF"),
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        "X81, X83, X84, X86, GAEB 90 (D83, D84, D86), Excel (.xlsx) oder PDF mit Textebene (Ergebnis unsicher) · maximal 25 MB · lokale Verarbeitung",
      ),
    ).toBeInTheDocument();
    expect(screen.getByLabelText(FILE_LABEL)).toHaveAttribute(
      "accept",
      ".xml,.x81,.x83,.x84,.x86,.d83,.d84,.d86,.xlsx,.xlsm,.pdf",
    );
    expect(
      screen.getByText("Import GAEB XML, GAEB 90, Excel und PDF · formale Regelprüfung R01–R10"),
    ).toBeInTheDocument();
    expect(screen.queryByText(/Milestone 1/)).toBeNull();
  });

  async function importPdf() {
    fetchMock.mockResolvedValueOnce(jsonResponse(syntheticPdfResult));
    render(<App />);
    const input = screen.getByLabelText(FILE_LABEL) as HTMLInputElement;
    await userEvent.upload(input, new File(["%PDF-1.4"], "synthetisch.pdf", { type: "application/pdf" }));
    await userEvent.click(screen.getByRole("button", { name: "Importieren und prüfen" }));
    await screen.findByText("PDF (unsicher)");
  }

  it("imports a PDF directly (no Excel preview) and marks it as uncertain everywhere", async () => {
    await importPdf();
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect((fetchMock.mock.calls[0] as [string])[0]).toBe("/api/projects");
    // Project strip, import log badge and one badge per finding card.
    expect(screen.getByText("synthetisch.pdf")).toBeInTheDocument();
    expect(screen.getAllByText("unsicher")).toHaveLength(1 + syntheticPdfResult.findings.length);
    expect(
      screen.getByText(
        "Aus PDF regelbasiert erkannt – Positionen, Mengen und Preise mit dem Original abgleichen.",
      ),
    ).toBeInTheDocument();
    expect(screen.getByText("Seite 3, Zeile 12:")).toBeInTheDocument();
    expect(metric("Positionen")).toHaveTextContent("5");
  });

  it("jumps from a PDF finding to the item with its page and the highlighted quote", async () => {
    await importPdf();
    await userEvent.click(
      within(findingCard("f1")).getByRole("button", { name: /Position und Textstelle anzeigen/ }),
    );
    const row = document.getElementById("position-01.01.0010") as HTMLElement;
    expect(row).toHaveClass("focused-row");
    expect(within(row).getByText("Seite 2")).toBeInTheDocument();
    expect(row.querySelector("mark")).toHaveTextContent("Aushub Boden");
  });

  it("shows a German refusal of a PDF and keeps the previous result", async () => {
    await importSyntheticResult();
    fetchMock.mockResolvedValueOnce(
      jsonResponse(
        { detail: "Die PDF-Datei enthält keine Textebene (vermutlich ein Scan)." },
        422,
      ),
    );
    const input = screen.getByLabelText(FILE_LABEL) as HTMLInputElement;
    await userEvent.upload(input, new File(["%PDF-1.4"], "scan.pdf", { type: "application/pdf" }));
    await userEvent.click(screen.getByRole("button", { name: "Importieren und prüfen" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("keine Textebene");
    expect(screen.getByText("synthetisch.x83")).toBeInTheDocument();
  });

  it("previews an .xlsx first, then imports it with the confirmed mapping", async () => {
    await importExcel();
    expect(fetchMock).toHaveBeenCalledTimes(2);
    const [previewUrl, previewInit] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(previewUrl).toBe("/api/excel/preview");
    expect((previewInit.body as FormData).get("file")).toBeInstanceOf(File);

    const [url, init] = fetchMock.mock.calls[1] as [string, RequestInit];
    expect(url).toBe("/api/projects");
    const body = init.body as FormData;
    expect((body.get("file") as File).name).toBe("synthetisch.xlsx");
    expect(JSON.parse(body.get("mapping") as string)).toEqual(syntheticExcelPreview.mapping);

    // The mapping panel is gone and the findings are shown.
    expect(screen.queryByRole("heading", { name: "Excel-Spalten zuordnen" })).toBeNull();
    expect(screen.getAllByRole("article")).toHaveLength(5);
    expect(metric("Positionen")).toHaveTextContent("5");
  });

  it("does not call the preview for an XML upload", async () => {
    await importSyntheticResult();
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect((fetchMock.mock.calls[0] as [string])[0]).toBe("/api/projects");
    expect(screen.getByText("GAEB DA XML · X83")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Spaltenzuordnung korrigieren" })).toBeNull();
    expect(screen.queryByRole("heading", { name: "Excel-Spalten zuordnen" })).toBeNull();
  });

  it("shows the German detail of a failed preview and keeps the previous result", async () => {
    await importSyntheticResult();
    fetchMock.mockResolvedValueOnce(
      jsonResponse({ detail: "Die Datei „kaputt.xlsx“ ist keine lesbare Excel-Datei (.xlsx)." }, 422),
    );
    await userEvent.click(screen.getByText("Anderes Leistungsverzeichnis prüfen"));
    await chooseExcel("kaputt.xlsx");
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Import nicht möglich");
    expect(alert).toHaveTextContent("Die Datei „kaputt.xlsx“ ist keine lesbare Excel-Datei (.xlsx).");
    expect(screen.queryByRole("heading", { name: "Excel-Spalten zuordnen" })).toBeNull();
    expect(screen.getByText("synthetisch.x83")).toBeInTheDocument();
    expect(screen.getAllByRole("article")).toHaveLength(5);
  });

  it("keeps the panel open and shows the error when the import fails", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(syntheticExcelPreview));
    render(<App />);
    await chooseExcel();
    await screen.findByRole("heading", { name: "Excel-Spalten zuordnen" });
    fetchMock.mockResolvedValueOnce(
      jsonResponse({ detail: "Die Spaltenzuordnung ist ungültig (z. B. eine Spalte doppelt zugeordnet)." }, 422),
    );
    await userEvent.click(confirm());
    expect(await screen.findByRole("alert")).toHaveTextContent("Die Spaltenzuordnung ist ungültig");
    expect(screen.getByRole("heading", { name: "Excel-Spalten zuordnen" })).toBeInTheDocument();
    expect(confirm()).toBeEnabled();
  });

  it("asks for a new preview when the sheet or the header row is changed", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(syntheticExcelPreview));
    render(<App />);
    await chooseExcel();
    await screen.findByRole("heading", { name: "Excel-Spalten zuordnen" });

    const other = {
      ...syntheticExcelPreview,
      mapping: { sheet: "Deckblatt", header_row: 1, columns: {} },
      detected: false,
      missing_required: ["oz", "short_text"],
    };
    fetchMock.mockResolvedValueOnce(jsonResponse(other));
    await userEvent.selectOptions(screen.getByLabelText("Tabellenblatt"), "Deckblatt");
    expect(
      await screen.findByText("Spalten konnten nicht automatisch erkannt werden – bitte zuordnen."),
    ).toBeInTheDocument();
    let body = (fetchMock.mock.calls[1] as [string, RequestInit])[1].body as FormData;
    expect(body.get("sheet")).toBe("Deckblatt");
    expect(body.has("header_row")).toBe(false);

    fetchMock.mockResolvedValueOnce(jsonResponse(syntheticExcelPreview));
    const row = screen.getByLabelText("Kopfzeile");
    await userEvent.clear(row);
    await userEvent.type(row, "3{Enter}");
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(3));
    body = (fetchMock.mock.calls[2] as [string, RequestInit])[1].body as FormData;
    expect(body.get("sheet")).toBe("Deckblatt");
    expect(body.get("header_row")).toBe("3");
  });

  it("cancels the mapping and shows the upload form again", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(syntheticExcelPreview));
    render(<App />);
    await chooseExcel();
    await screen.findByRole("heading", { name: "Excel-Spalten zuordnen" });
    await userEvent.click(screen.getByRole("button", { name: "Abbrechen" }));
    expect(screen.queryByRole("heading", { name: "Excel-Spalten zuordnen" })).toBeNull();
    expect(screen.getByLabelText(FILE_LABEL)).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("shows the source of an Excel project and the button to correct the mapping", async () => {
    await importExcel();
    expect(screen.getByText("Excel · Blatt „LV“")).toBeInTheDocument();
    expect(screen.queryByText(/^GAEB DA XML · /)).toBeNull();
    expect(screen.getByRole("button", { name: "Spaltenzuordnung korrigieren" })).toBeInTheDocument();
  });

  it("re-imports with a corrected mapping into a new project and keeps the old one", async () => {
    await importExcel();
    const corrected = {
      ...syntheticExcelResult.project.excel_mapping!,
      columns: { oz: 0, short_text: 2, long_text: 1, quantity: 3, unit: 4 },
    };
    const correctedResult = {
      ...syntheticExcelResult,
      project: { ...syntheticExcelResult.project, id: "second-project", excel_mapping: corrected },
    };
    // The preview of the held file returns the auto-detected mapping; the panel must still
    // start with the mapping of the current project.
    fetchMock.mockResolvedValueOnce(jsonResponse(syntheticExcelPreview));
    await userEvent.click(screen.getByRole("button", { name: "Spaltenzuordnung korrigieren" }));
    await screen.findByRole("heading", { name: "Excel-Spalten zuordnen" });
    const previewBody = (fetchMock.mock.calls[2] as [string, RequestInit])[1].body as FormData;
    expect(previewBody.get("sheet")).toBe("LV");
    expect(previewBody.get("header_row")).toBe("3");
    expect((previewBody.get("file") as File).name).toBe("synthetisch.xlsx");

    await userEvent.selectOptions(screen.getByLabelText("Kurztext*"), "2");
    await userEvent.selectOptions(screen.getByLabelText("Langtext"), "1");
    fetchMock.mockResolvedValueOnce(jsonResponse(correctedResult));
    await userEvent.click(confirm());
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(4));

    const [url, init] = fetchMock.mock.calls[3] as [string, RequestInit];
    expect(url).toBe("/api/projects");
    expect(JSON.parse((init.body as FormData).get("mapping") as string)).toEqual(corrected);
    expect(((init.body as FormData).get("file") as File).name).toBe("synthetisch.xlsx");
    // No DELETE call: the first project stays on the server.
    expect(fetchMock.mock.calls.map((call) => (call[1] as RequestInit).method)).not.toContain(
      "DELETE",
    );
    await waitFor(() =>
      expect(screen.queryByRole("heading", { name: "Excel-Spalten zuordnen" })).toBeNull(),
    );
  });

  it("starts the correction with the mapping of the current project", async () => {
    await importExcel();
    const swapped = {
      ...syntheticExcelPreview,
      mapping: { sheet: "LV", header_row: 3, columns: { oz: 0, short_text: 1 } },
    };
    fetchMock.mockResolvedValueOnce(jsonResponse(swapped));
    await userEvent.click(screen.getByRole("button", { name: "Spaltenzuordnung korrigieren" }));
    await screen.findByRole("heading", { name: "Excel-Spalten zuordnen" });
    // Menge and Einheit come from the stored project mapping, not from the new detection.
    expect((screen.getByLabelText("Menge") as HTMLSelectElement).value).toBe("3");
    expect((screen.getByLabelText("Einheit") as HTMLSelectElement).value).toBe("4");
  });

  it("removes the correction button once the project is deleted", async () => {
    await importExcel();
    vi.spyOn(window, "confirm").mockReturnValue(true);
    fetchMock.mockResolvedValueOnce(new Response(null, { status: 204 }));
    await userEvent.click(screen.getByRole("button", { name: "Projekt und Upload löschen" }));
    await waitFor(() => expect(screen.queryByText("Excel · Blatt „LV“")).toBeNull());
    expect(screen.queryByRole("button", { name: "Spaltenzuordnung korrigieren" })).toBeNull();
  });

  it("offers no correction after an XML project replaced the Excel project", async () => {
    await importExcel();
    fetchMock.mockResolvedValueOnce(jsonResponse(syntheticResult));
    await userEvent.click(screen.getByText("Anderes Leistungsverzeichnis prüfen"));
    await upload("synthetisch.x83");
    await screen.findByText("GAEB DA XML · X83");
    expect(screen.queryByRole("button", { name: "Spaltenzuordnung korrigieren" })).toBeNull();
  });
});
