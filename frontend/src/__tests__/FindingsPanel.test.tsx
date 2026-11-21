import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { FindingsPanel } from "../components/FindingsPanel";
import {
  syntheticDuplicateFinding,
  syntheticLumpSumFinding,
  syntheticResult,
} from "./syntheticResult";

function renderPanel(overrides: Partial<Parameters<typeof FindingsPanel>[0]> = {}) {
  const onJump = vi.fn();
  render(
    <FindingsPanel
      findings={syntheticResult.findings}
      nodes={syntheticResult.nodes}
      items={syntheticResult.items}
      onJump={onJump}
      {...overrides}
    />,
  );
  return { onJump };
}

function shownIds(): string[] {
  return screen
    .queryAllByRole("article")
    .map((card) => /Begruendung (f\d)/.exec(card.textContent ?? "")?.[1] ?? "?");
}

describe("FindingsPanel", () => {
  it("shows all findings and the count", () => {
    renderPanel();
    expect(shownIds().sort()).toEqual(["f1", "f2", "f3", "f4", "f5"]);
    expect(screen.getByText("5 von 5 Befunden")).toBeInTheDocument();
  });

  it("sorts by severity first", () => {
    renderPanel();
    const order = shownIds();
    expect(order.slice(0, 2).sort()).toEqual(["f1", "f5"]);
    expect(order.slice(2, 4).sort()).toEqual(["f3", "f4"]);
    expect(order[4]).toBe("f2");
  });

  it("filters by severity: hoch hides medium and low", async () => {
    renderPanel();
    await userEvent.selectOptions(screen.getByLabelText("Schwere"), "hoch");
    expect(shownIds().sort()).toEqual(["f1", "f5"]);
    expect(screen.getByText("2 von 5 Befunden")).toBeInTheDocument();
  });

  it("filters by category", async () => {
    renderPanel();
    await userEvent.selectOptions(screen.getByLabelText("Kategorie"), "Risiko");
    expect(shownIds()).toEqual(["f4"]);
    await userEvent.selectOptions(screen.getByLabelText("Kategorie"), "Nachtrag");
    expect(shownIds()).toEqual(["f5"]);
    await userEvent.selectOptions(screen.getByLabelText("Kategorie"), "Fehler");
    expect(shownIds().sort()).toEqual(["f1", "f2", "f3"]);
  });

  it("filters by source", async () => {
    renderPanel();
    await userEvent.selectOptions(screen.getByLabelText("Quelle"), "Modell");
    expect(shownIds().sort()).toEqual(["f4", "f5"]);
    await userEvent.selectOptions(screen.getByLabelText("Quelle"), "Regel");
    expect(shownIds().sort()).toEqual(["f1", "f2", "f3"]);
  });

  it("filters by title including findings in its subtitles", async () => {
    renderPanel();
    const select = screen.getByLabelText("Titel");
    await userEvent.selectOptions(select, "01");
    expect(shownIds().sort()).toEqual(["f1", "f4"]);
    await userEvent.selectOptions(select, "01.01");
    expect(shownIds()).toEqual(["f1"]);
    await userEvent.selectOptions(select, "02");
    expect(shownIds().sort()).toEqual(["f2", "f3", "f5"]);
  });

  it("lists the titles from the result nodes in tree order", () => {
    renderPanel();
    const options = within(screen.getByLabelText("Titel")).getAllByRole("option");
    expect(options.map((option) => option.getAttribute("value"))).toEqual([
      "all",
      "01",
      "01.01",
      "02",
    ]);
    expect(options[2].textContent).toContain("Aushub");
  });

  it("combines filters and can reset them", async () => {
    renderPanel();
    await userEvent.selectOptions(screen.getByLabelText("Titel"), "02");
    await userEvent.selectOptions(screen.getByLabelText("Quelle"), "Modell");
    await userEvent.selectOptions(screen.getByLabelText("Schwere"), "hoch");
    expect(shownIds()).toEqual(["f5"]);
    expect(screen.getByText("1 von 5 Befunden")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Filter zurücksetzen" }));
    expect(shownIds()).toHaveLength(5);
    expect(screen.queryByRole("button", { name: "Filter zurücksetzen" })).toBeNull();
  });

  it("explains when the filters hide everything", async () => {
    renderPanel();
    await userEvent.selectOptions(screen.getByLabelText("Titel"), "01.01");
    await userEvent.selectOptions(screen.getByLabelText("Quelle"), "Modell");
    expect(shownIds()).toEqual([]);
    expect(screen.getByText("Keine Befunde für diese Filter.")).toBeInTheDocument();
    expect(screen.getByText("0 von 5 Befunden")).toBeInTheDocument();
  });

  it("shows the empty state when there are no findings", () => {
    renderPanel({ findings: [] });
    expect(
      screen.getByText("Keine formalen Auffälligkeiten durch R01–R10 gefunden."),
    ).toBeInTheDocument();
    expect(screen.queryByLabelText("Schwere")).toBeNull();
  });

  it("shows source, category and the unknown value share", () => {
    renderPanel();
    const card = screen.getAllByRole("article").find((c) => c.textContent?.includes("f3"));
    expect(card).toBeDefined();
    expect(within(card!).getByText("Regel")).toBeInTheDocument();
    expect(within(card!).getByText("12,5 %")).toBeInTheDocument();
    const modelCard = screen.getAllByRole("article").find((c) => c.textContent?.includes("f4"));
    expect(within(modelCard!).getByText("Modell")).toBeInTheDocument();
    expect(within(modelCard!).getByText("Risiko")).toBeInTheDocument();
  });

  it("jumps to the first item of a finding with its quote", async () => {
    const { onJump } = renderPanel();
    const card = screen.getAllByRole("article").find((c) => c.textContent?.includes("f1"))!;
    await userEvent.click(within(card).getByRole("button", { name: /Position und Textstelle anzeigen/ }));
    expect(onJump).toHaveBeenCalledWith("01.01.0010", "Aushub Boden");
  });

  it("shows the rule range R01–R10 in the heading and the badges", () => {
    renderPanel();
    expect(screen.getByRole("heading", { name: "Prüfungsergebnisse nach R01–R10" })).toBeInTheDocument();
    expect(screen.getByText("R01 · R02 · R03 · R04 · R05 · R06 · R07 · R08 · R09 · R10")).toBeInTheDocument();
  });

  it.each([
    ["R05", "Langtext prüfen"],
    ["R06", "Einheit zur Leistung prüfen"],
    ["R07", "Dublette prüfen"],
    ["R08", "Mengenausreißer prüfen"],
    ["R09", "Einheitspreis prüfen"],
    ["R10", "Pauschale mit hohem Wertanteil"],
  ])("names %s in German", (checkId, name) => {
    renderPanel({
      findings: [{ ...syntheticDuplicateFinding, id: "f6", check_id: checkId }],
    });
    const card = screen.getByRole("article");
    expect(within(card).getByText(checkId)).toBeInTheDocument();
    expect(within(card).getByText(name)).toBeInTheDocument();
  });

  it("shows the R10 lump sum as a risk with its value share", () => {
    renderPanel({ findings: [syntheticLumpSumFinding] });
    const card = screen.getByRole("article");
    expect(within(card).getByText("Pauschale mit hohem Wertanteil")).toBeInTheDocument();
    expect(within(card).getByText("Risiko")).toBeInTheDocument();
    expect(within(card).getByText("53,05 %")).toBeInTheDocument();
  });

  it("filters the category Risiko down to the R10 finding", async () => {
    renderPanel({ findings: [syntheticDuplicateFinding, syntheticLumpSumFinding] });
    expect(shownIds().sort()).toEqual(["f6", "f7"]);
    await userEvent.selectOptions(screen.getByLabelText("Kategorie"), "Risiko");
    expect(shownIds()).toEqual(["f7"]);
    await userEvent.selectOptions(screen.getByLabelText("Kategorie"), "Fehler");
    expect(shownIds()).toEqual(["f6"]);
  });
});
