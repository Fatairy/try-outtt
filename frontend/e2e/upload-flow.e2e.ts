import fs from "node:fs";
import { expect, test, type Locator, type Page } from "@playwright/test";
import {
  BACKEND_URL,
  LV24069_D86,
  PROJEKT_004,
  PROJEKT_004_PDF,
  SKIP_REASON,
  datasetFile,
  excelSamplePath,
} from "./dataset";

const IMPORT_BUTTON = "Importieren und prüfen";
const FINDING_CARDS = "article.finding-card";
const PAGE_SIZE = 50;

const normalize = (text: string) => text.replace(/\s+/g, " ").trim();

function metric(page: Page, label: string): Locator {
  return page
    .locator(".metric")
    .filter({ has: page.getByText(label, { exact: true }) })
    .locator("strong");
}

/** After a first import the upload form sits inside a closed details element. */
async function openUploadPanel(page: Page): Promise<void> {
  const toggle = page.getByText("Anderes Leistungsverzeichnis prüfen");
  if (await toggle.isVisible()) await toggle.click();
}

async function chooseFile(page: Page, file: string | { name: string; mimeType: string; buffer: Buffer }) {
  // The input is visually hidden; its label text changes once a file is chosen.
  await page.locator('input[type="file"]').setInputFiles(file);
}

test.describe("Upload bis Befundliste", () => {
  test("X83: Importprotokoll, Befunde, Filter, Sprung zur Textstelle, Bewertung (F2.5)", async ({
    page,
    request,
  }) => {
    const x83 = datasetFile(PROJEKT_004);
    test.skip(x83 === null, SKIP_REASON);

    await page.goto("/");
    await chooseFile(page, x83!);
    const [uploadResponse] = await Promise.all([
      page.waitForResponse(
        (response) =>
          response.request().method() === "POST" && new URL(response.url()).pathname === "/api/projects",
      ),
      page.getByRole("button", { name: IMPORT_BUTTON }).click(),
    ]);
    const projectId = ((await uploadResponse.json()) as { project: { id: string } }).project.id;

    // Importprotokoll (F1.7)
    await expect(metric(page, "Titel und Untertitel")).toHaveText("4");
    await expect(metric(page, "Positionen")).toHaveText("50");
    await expect(metric(page, "LV-Summe")).toHaveText("nicht bepreist");
    await expect(page.getByText("Import abgeschlossen")).toBeVisible();

    // Befundliste (F2.1) und Filter (F2.3)
    await expect(page.getByRole("button", { name: "Prüfungsergebnisse 7" })).toBeVisible();
    await expect(page.locator(FINDING_CARDS)).toHaveCount(7);
    await page.getByLabel("Schwere").selectOption({ label: "hoch" });
    await expect(page.getByText("Keine Befunde für diese Filter.")).toBeVisible();
    await page.getByLabel("Schwere").selectOption({ label: "niedrig" });
    await expect(page.getByText("7 von 7 Befunden")).toBeVisible();
    await page.getByLabel("Schwere").selectOption({ label: "Alle" });
    await expect(page.getByText("7 von 7 Befunden")).toBeVisible();

    // Sprung zur Position mit hervorgehobener Textstelle (F2.4)
    const firstCard = page.locator(FINDING_CARDS).first();
    const quote = normalize((await firstCard.locator("blockquote").innerText()).replace(/^„|“$/g, ""));
    await firstCard.getByRole("button", { name: /Position und Textstelle anzeigen/ }).click();
    const focusedRow = page.locator("tr.focused-row");
    await expect(focusedRow).toBeVisible();
    const mark = focusedRow.locator("mark").first();
    await expect(mark).toBeVisible();
    expect(normalize(await mark.innerText())).toBe(quote);

    // Befund bewerten (F2.5): ablehnen, ausblenden, im Backend gespeichert
    await page.getByRole("button", { name: "Prüfungsergebnisse 7" }).click();
    const card = page.locator(FINDING_CARDS).first();
    await card.getByRole("button", { name: "Ablehnen" }).click();
    await expect(card).toHaveClass(/review-rejected/);
    await expect(card.getByText("Abgelehnt")).toBeVisible();
    await page.getByLabel("Bewertung").selectOption({ label: "Ohne abgelehnte" });
    await expect(page.getByText("6 von 7 Befunden")).toBeVisible();
    const stored = await request.get(`${BACKEND_URL}/api/projects/${projectId}`);
    expect(stored.ok()).toBe(true);
    const { reviews } = (await stored.json()) as { reviews: Record<string, { status: string }> };
    expect(Object.values(reviews).map((review) => review.status)).toEqual(["rejected"]);

    // Leistungsverzeichnis: Suche über Tabelle (F1.8)
    await page.getByRole("button", { name: /^Leistungsverzeichnis/ }).click();
    await page.getByRole("searchbox").fill("0001");
    await expect(page.locator(".boq-table-panel tbody tr").first()).toBeVisible();
    expect(await page.locator(".boq-table-panel tbody tr").count()).toBeGreaterThanOrEqual(1);
  });

  test("GAEB 90 D86: Import, LV-Summe, Befunde, Seitenwechsel", async ({ page }) => {
    const d86 = datasetFile(LV24069_D86);
    test.skip(d86 === null, SKIP_REASON);

    await page.goto("/");
    await chooseFile(page, d86!);
    const [uploadResponse] = await Promise.all([
      page.waitForResponse(
        (response) =>
          response.request().method() === "POST" && new URL(response.url()).pathname === "/api/projects",
      ),
      page.getByRole("button", { name: IMPORT_BUTTON }).click(),
    ]);
    expect(uploadResponse.status()).toBe(200);
    const body = (await uploadResponse.json()) as { findings: unknown[] };
    // The number of findings is read from the response: no rule counts are hard-coded here.
    const findingCount = body.findings.length;

    // Importprotokoll (F1.4, F1.7): Struktur, LV-Summe aus den Preissätzen, Quelle
    await expect(metric(page, "Positionen")).toHaveText("197");
    await expect(metric(page, "Titel und Untertitel")).toHaveText("35");
    await expect(metric(page, "LV-Summe")).toContainText("536.991,65");
    await expect(page.getByText("GAEB 90 · D86")).toBeVisible();
    await expect(page.getByText("Import abgeschlossen")).toBeVisible();

    // Befundliste, bei mehr als 50 Befunden seitenweise
    await expect(page.getByRole("button", { name: `Prüfungsergebnisse ${findingCount}` })).toBeVisible();
    if (findingCount > PAGE_SIZE) {
      const pages = Math.ceil(findingCount / PAGE_SIZE);
      await expect(page.locator(FINDING_CARDS)).toHaveCount(PAGE_SIZE);
      await expect(page.getByText(`Seite 1 von ${pages}`)).toBeVisible();
      await page.getByRole("button", { name: "Weiter" }).click();
      await expect(page.getByText(`Seite 2 von ${pages}`)).toBeVisible();
    } else {
      await expect(page.locator(FINDING_CARDS)).toHaveCount(findingCount);
    }

    // Sprung zur Position mit hervorgehobener Zeile (F2.4)
    await page
      .locator(FINDING_CARDS)
      .first()
      .getByRole("button", { name: /Position und Textstelle anzeigen/ })
      .click();
    await expect(page.locator("tr.focused-row")).toBeVisible();
  });

  test("PDF: Import unsicher, Befunde, Sprung zur Textstelle mit Seitenangabe", async ({ page }) => {
    const pdf = datasetFile(PROJEKT_004_PDF);
    test.skip(pdf === null, SKIP_REASON);

    await page.goto("/");
    await expect(page.getByText("Schritt 1 · GAEB DA XML, GAEB 90, Excel oder PDF")).toBeVisible();
    await chooseFile(page, pdf!);
    const [uploadResponse] = await Promise.all([
      page.waitForResponse(
        (response) =>
          response.request().method() === "POST" && new URL(response.url()).pathname === "/api/projects",
      ),
      page.getByRole("button", { name: IMPORT_BUTTON }).click(),
    ]);
    expect(uploadResponse.status()).toBe(200);
    const body = (await uploadResponse.json()) as { findings: unknown[] };
    // The number of findings is read from the response: no rule counts are hard-coded here.
    const findingCount = body.findings.length;

    // Quelle und Importprotokoll sind als unsicher gekennzeichnet (F1.3)
    await expect(page.getByText("PDF (unsicher)")).toBeVisible();
    await expect(page.locator(".import-log .uncertain-badge")).toHaveText("unsicher");
    await expect(
      page.getByText("Aus PDF regelbasiert erkannt – Positionen, Mengen und Preise mit dem Original abgleichen."),
    ).toBeVisible();
    await expect(page.getByText(/^PDF-Import: Die Struktur wurde regelbasiert/)).toBeVisible();
    await expect(metric(page, "Positionen")).toHaveText("50");
    await expect(metric(page, "Titel und Untertitel")).toHaveText("4");
    await expect(metric(page, "LV-Summe")).toHaveText("nicht bepreist");

    // Befundliste: jeder Befund ist unsicher
    await expect(page.getByRole("button", { name: `Prüfungsergebnisse ${findingCount}` })).toBeVisible();
    if (findingCount === 0) {
      await expect(page.getByText("Keine Befunde")).toBeVisible();
      return;
    }
    const shown = Math.min(findingCount, PAGE_SIZE);
    await expect(page.locator(FINDING_CARDS)).toHaveCount(shown);
    await expect(page.locator(`${FINDING_CARDS} .uncertain-badge`)).toHaveCount(shown);

    // Sprung zur Position mit Seitenangabe und hervorgehobener Textstelle (F2.4)
    const firstCard = page.locator(FINDING_CARDS).first();
    const quote = normalize((await firstCard.locator("blockquote").innerText()).replace(/^„|“$/g, ""));
    await firstCard.getByRole("button", { name: /Position und Textstelle anzeigen/ }).click();
    const focusedRow = page.locator("tr.focused-row");
    await expect(focusedRow).toBeVisible();
    await expect(focusedRow.getByText(/^Seite \d+$/)).toBeVisible();
    const mark = focusedRow.locator("mark").first();
    await expect(mark).toBeVisible();
    expect(normalize(await mark.innerText())).toBe(quote);
  });

  test("Excel: Spaltenzuordnung bestätigen und importieren", async ({ page }) => {
    const sample = excelSamplePath();
    test.skip(datasetFile(PROJEKT_004) === null || !fs.existsSync(sample), SKIP_REASON);

    await page.goto("/");
    await chooseFile(page, sample);
    await page.getByRole("button", { name: IMPORT_BUTTON }).click();

    await expect(page.getByRole("heading", { name: "Excel-Spalten zuordnen" })).toBeVisible();
    await expect(page.getByLabel("Tabellenblatt")).toHaveValue("LV");
    await expect(page.getByLabel("Ordnungszahl (OZ)*")).toHaveValue("0");
    await expect(page.getByLabel("Kurztext*")).toHaveValue("1");

    await page.getByRole("button", { name: IMPORT_BUTTON }).click();
    await expect(metric(page, "Titel und Untertitel")).toHaveText("4");
    await expect(metric(page, "Positionen")).toHaveText("50");
    await expect(page.getByRole("button", { name: "Prüfungsergebnisse 7" })).toBeVisible();
    await expect(page.locator(FINDING_CARDS)).toHaveCount(7);
  });

  test("Fehlerhafte Datei: deutsche Meldung, vorheriges Ergebnis bleibt sichtbar", async ({ page }) => {
    const x83 = datasetFile(PROJEKT_004);
    await page.goto("/");
    if (x83) {
      // With the dataset present, also prove that the earlier result survives the failed import.
      await chooseFile(page, x83);
      await page.getByRole("button", { name: IMPORT_BUTTON }).click();
      await expect(page.locator(FINDING_CARDS)).toHaveCount(7);
      await openUploadPanel(page);
    }

    await chooseFile(page, {
      name: "kaputt.x83",
      mimeType: "application/xml",
      buffer: Buffer.from("das ist kein GAEB"),
    });
    await page.getByRole("button", { name: IMPORT_BUTTON }).click();

    const alert = page.getByRole("alert");
    await expect(alert).toContainText("Import nicht möglich");
    await expect(alert).toContainText("keine lesbare XML-Datei");
    if (x83) {
      await expect(page.getByText(PROJEKT_004)).toBeVisible();
      await expect(page.locator(FINDING_CARDS)).toHaveCount(7);
    }
  });
});
