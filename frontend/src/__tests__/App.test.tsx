import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { syntheticResult } from "./syntheticResult";

const fetchMock = vi.fn();

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

async function upload(name: string) {
  const input = screen.getByLabelText("XML-Datei auswählen") as HTMLInputElement;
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
    expect(screen.getByText("Wahlposition")).toBeInTheDocument();
    expect(screen.getByText("1.234,5")).toBeInTheDocument();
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
