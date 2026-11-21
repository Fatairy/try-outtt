import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { FindingsPanel } from "../components/FindingsPanel";
import type { FindingReview, FindingReviewUpdate } from "../types";
import {
  syntheticDuplicateFinding,
  syntheticLumpSumFinding,
  syntheticManyFindings,
  syntheticPdfResult,
  syntheticResult,
} from "./syntheticResult";

function renderPanel(overrides: Partial<Parameters<typeof FindingsPanel>[0]> = {}) {
  const onJump = vi.fn();
  const onReview = vi.fn().mockResolvedValue(undefined);
  render(
    <FindingsPanel
      findings={syntheticResult.findings}
      nodes={syntheticResult.nodes}
      items={syntheticResult.items}
      reviews={{}}
      onReview={onReview}
      onJump={onJump}
      {...overrides}
    />,
  );
  return { onJump, onReview };
}

describe("FindingsPanel uncertain findings (PDF import)", () => {
  it("shows the badge 'unsicher' only on findings of an uncertain import", () => {
    renderPanel({ findings: syntheticPdfResult.findings });
    expect(screen.getAllByText("unsicher")).toHaveLength(syntheticPdfResult.findings.length);
    const card = cardOf("f1");
    expect(within(card).getByText("unsicher")).toBeInTheDocument();
  });

  it("shows no badge for certain findings", () => {
    renderPanel();
    expect(screen.queryByText("unsicher")).toBeNull();
  });

  it("marks exactly the uncertain finding in a mixed list", () => {
    const findings = syntheticResult.findings.map((entry) =>
      entry.id === "f2" ? { ...entry, uncertain: true } : entry,
    );
    renderPanel({ findings });
    expect(screen.getAllByText("unsicher")).toHaveLength(1);
    expect(within(cardOf("f2")).getByText("unsicher")).toBeInTheDocument();
    expect(within(cardOf("f1")).queryByText("unsicher")).toBeNull();
  });
});

function review(status: FindingReview["status"], comment = ""): FindingReview {
  return { status, comment, updated_at: "2026-01-01T00:00:00Z" };
}

function cardOf(id: string): HTMLElement {
  const card = screen.getAllByRole("article").find((c) => c.textContent?.includes(`Begruendung ${id}`));
  if (!card) throw new Error(`Befund ${id} nicht gefunden`);
  return card;
}

/** The panel with a real review state, as App keeps it. */
function StatefulPanel({ fail = false }: { fail?: boolean }) {
  const [reviews, setReviews] = useState<Record<string, FindingReview>>({});
  async function onReview(findingId: string, update: FindingReviewUpdate) {
    if (fail) throw new Error("Server nicht erreichbar");
    setReviews((current) => ({ ...current, [findingId]: { ...update, updated_at: null } }));
  }
  return (
    <FindingsPanel
      findings={syntheticResult.findings}
      nodes={syntheticResult.nodes}
      items={syntheticResult.items}
      reviews={reviews}
      onReview={onReview}
      onJump={vi.fn()}
    />
  );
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

describe("FindingsPanel review (F2.5)", () => {
  it("shows every finding as Offen without a stored review", () => {
    renderPanel();
    for (const card of screen.getAllByRole("article")) {
      expect(within(card).getByText("Offen")).toBeInTheDocument();
      expect(card).not.toHaveClass("review-rejected");
    }
  });

  it("calls onReview with the rejected status and the comment when Ablehnen is clicked", async () => {
    const { onReview } = renderPanel();
    await userEvent.click(within(cardOf("f1")).getByRole("button", { name: "Ablehnen" }));
    expect(onReview).toHaveBeenCalledWith("f1", { status: "rejected", comment: "" });
  });

  it("sends the text typed so far together with the new status", async () => {
    const { onReview } = renderPanel();
    await userEvent.type(within(cardOf("f2")).getByLabelText("Kommentar"), "Bauherr bestätigt");
    await userEvent.click(within(cardOf("f2")).getByRole("button", { name: "Bestätigen" }));
    expect(onReview).toHaveBeenCalledWith("f2", { status: "confirmed", comment: "Bauherr bestätigt" });
  });

  it("marks a rejected card with the class review-rejected and the badge Abgelehnt", async () => {
    render(<StatefulPanel />);
    await userEvent.click(within(cardOf("f1")).getByRole("button", { name: "Ablehnen" }));
    const card = cardOf("f1");
    await waitFor(() => expect(card).toHaveClass("review-rejected"));
    expect(within(card).getByText("Abgelehnt")).toBeInTheDocument();
    expect(within(card).getByRole("button", { name: "Ablehnen" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(within(card).getByRole("button", { name: "Bestätigen" })).toHaveAttribute(
      "aria-pressed",
      "false",
    );
    // The rejected finding stays in the list: it is only marked.
    expect(screen.getAllByRole("article")).toHaveLength(5);
    expect(cardOf("f2")).not.toHaveClass("review-rejected");
  });

  it("marks a confirmed card as Bestätigt without the rejected styling", () => {
    renderPanel({ reviews: { f3: review("confirmed") } });
    const card = cardOf("f3");
    expect(within(card).getByText("Bestätigt")).toBeInTheDocument();
    expect(card).toHaveClass("review-confirmed");
    expect(card).not.toHaveClass("review-rejected");
    expect(within(card).getByRole("button", { name: "Bestätigen" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
  });

  it("Zurücksetzen sends the open status with an empty comment", async () => {
    const { onReview } = renderPanel({ reviews: { f1: review("rejected", "alt") } });
    await userEvent.click(within(cardOf("f1")).getByRole("button", { name: "Zurücksetzen" }));
    expect(onReview).toHaveBeenCalledWith("f1", { status: "open", comment: "" });
  });

  it("shows the stored comment in a textarea limited to 2000 characters", () => {
    renderPanel({ reviews: { f1: review("rejected", "bereits geklärt") } });
    const textarea = within(cardOf("f1")).getByLabelText("Kommentar") as HTMLTextAreaElement;
    expect(textarea.value).toBe("bereits geklärt");
    expect(textarea).toHaveAttribute("maxlength", "2000");
  });

  it("Kommentar speichern sends the textarea text with the current status", async () => {
    const { onReview } = renderPanel({ reviews: { f1: review("rejected", "alt") } });
    const textarea = within(cardOf("f1")).getByLabelText("Kommentar");
    await userEvent.clear(textarea);
    await userEvent.type(textarea, "neuer Text");
    await userEvent.click(within(cardOf("f1")).getByRole("button", { name: "Kommentar speichern" }));
    expect(onReview).toHaveBeenCalledWith("f1", { status: "rejected", comment: "neuer Text" });
  });

  it("filters: Ohne abgelehnte hides rejected cards and the count follows", async () => {
    renderPanel({ reviews: { f1: review("rejected"), f2: review("confirmed") } });
    expect(screen.getByText("5 von 5 Befunden")).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("Bewertung"), "Ohne abgelehnte");
    expect(shownIds().sort()).toEqual(["f2", "f3", "f4", "f5"]);
    expect(screen.getByText("4 von 5 Befunden")).toBeInTheDocument();
  });

  it("filters by Bestätigt, Abgelehnt and Offen", async () => {
    renderPanel({ reviews: { f1: review("rejected"), f2: review("confirmed"), f3: review("open", "nur Notiz") } });
    const select = screen.getByLabelText("Bewertung");
    await userEvent.selectOptions(select, "Bestätigt");
    expect(shownIds()).toEqual(["f2"]);
    await userEvent.selectOptions(select, "Abgelehnt");
    expect(shownIds()).toEqual(["f1"]);
    await userEvent.selectOptions(select, "Offen");
    expect(shownIds().sort()).toEqual(["f3", "f4", "f5"]);
    await userEvent.selectOptions(select, "Alle");
    expect(shownIds()).toHaveLength(5);
  });

  it("lists the Bewertung options in a fixed order", () => {
    renderPanel();
    const options = within(screen.getByLabelText("Bewertung")).getAllByRole("option");
    expect(options.map((option) => option.getAttribute("value"))).toEqual([
      "all",
      "not_rejected",
      "open",
      "confirmed",
      "rejected",
    ]);
  });

  it("counts the Bewertung filter as an active filter and resets it", async () => {
    renderPanel({ reviews: { f1: review("rejected") } });
    expect(screen.queryByRole("button", { name: "Filter zurücksetzen" })).toBeNull();
    await userEvent.selectOptions(screen.getByLabelText("Bewertung"), "Ohne abgelehnte");
    await userEvent.click(screen.getByRole("button", { name: "Filter zurücksetzen" }));
    expect((screen.getByLabelText("Bewertung") as HTMLSelectElement).value).toBe("all");
    expect(shownIds()).toHaveLength(5);
  });

  it("shows an inline alert and keeps the previous status when saving fails", async () => {
    render(<StatefulPanel fail />);
    await userEvent.click(within(cardOf("f1")).getByRole("button", { name: "Ablehnen" }));
    const card = cardOf("f1");
    expect(await within(card).findByRole("alert")).toHaveTextContent(
      "Die Bewertung konnte nicht gespeichert werden.",
    );
    expect(card).not.toHaveClass("review-rejected");
    expect(within(card).getByText("Offen")).toBeInTheDocument();
    expect(within(card).getByRole("button", { name: "Ablehnen" })).toHaveAttribute(
      "aria-pressed",
      "false",
    );
    // Other cards show no alert.
    expect(within(cardOf("f2")).queryByRole("alert")).toBeNull();
  });

  it("clears the alert after a successful save and locks the buttons while saving", async () => {
    let finish: () => void = () => {};
    const onReview = vi
      .fn()
      .mockRejectedValueOnce(new Error("kaputt"))
      .mockReturnValueOnce(new Promise<void>((resolve) => (finish = resolve)));
    renderPanel({ onReview });
    const card = cardOf("f1");
    await userEvent.click(within(card).getByRole("button", { name: "Ablehnen" }));
    expect(await within(card).findByRole("alert")).toBeInTheDocument();

    await userEvent.click(within(card).getByRole("button", { name: "Ablehnen" }));
    expect(within(card).getByRole("button", { name: "Ablehnen" })).toBeDisabled();
    expect(within(card).getByRole("button", { name: "Kommentar speichern" })).toBeDisabled();
    finish();
    await waitFor(() => expect(within(card).queryByRole("alert")).toBeNull());
    expect(within(card).getByRole("button", { name: "Ablehnen" })).toBeEnabled();
  });
});

describe("FindingsPanel draft comment and hint (hardening)", () => {
  it("Zurücksetzen clears an unsaved draft even if the stored comment does not change", async () => {
    // onReview resolves without changing the stored props, as when nothing was stored before.
    const { onReview } = renderPanel();
    const textarea = within(cardOf("f1")).getByLabelText("Kommentar") as HTMLTextAreaElement;
    await userEvent.type(textarea, "nur ein Entwurf");
    expect(textarea.value).toBe("nur ein Entwurf");
    await userEvent.click(within(cardOf("f1")).getByRole("button", { name: "Zurücksetzen" }));
    expect(onReview).toHaveBeenCalledWith("f1", { status: "open", comment: "" });
    expect((within(cardOf("f1")).getByLabelText("Kommentar") as HTMLTextAreaElement).value).toBe("");
  });

  it("tells that Bestätigen and Ablehnen save the comment as well", () => {
    renderPanel();
    for (const id of ["f1", "f2", "f3", "f4", "f5"]) {
      expect(
        within(cardOf(id)).getByText("Bestätigen und Ablehnen speichern den Kommentar mit."),
      ).toBeVisible();
    }
  });
});

describe("FindingsPanel pagination (hardening)", () => {
  const manyFindings = syntheticManyFindings(3000);
  const navigationName = "Seiten der Befundliste";

  function renderMany(findings = manyFindings) {
    return renderPanel({ findings });
  }

  function navigation(): HTMLElement {
    return screen.getByRole("navigation", { name: navigationName });
  }

  function firstShown(): string {
    return /Synthetische Begruendung (\d+)/.exec(screen.getAllByRole("article")[0].textContent ?? "")?.[1] ?? "?";
  }

  it("renders only 50 of 3,000 findings and says which page it is", () => {
    renderMany();
    expect(screen.getAllByRole("article")).toHaveLength(50);
    expect(screen.getByText("Seite 1 von 60")).toBeInTheDocument();
    expect(screen.getByText("3.000 von 3.000 Befunden")).toBeInTheDocument();
  });

  it("goes to the next and the previous page; the buttons are disabled at the ends", async () => {
    renderMany();
    const nav = within(navigation());
    expect(nav.getByRole("button", { name: "Zurück" })).toBeDisabled();
    const firstOfPageOne = firstShown();
    await userEvent.click(nav.getByRole("button", { name: "Weiter" }));
    expect(screen.getByText("Seite 2 von 60")).toBeInTheDocument();
    expect(screen.getAllByRole("article")).toHaveLength(50);
    expect(firstShown()).not.toBe(firstOfPageOne);
    expect(nav.getByRole("button", { name: "Zurück" })).toBeEnabled();
    await userEvent.click(nav.getByRole("button", { name: "Zurück" }));
    expect(screen.getByText("Seite 1 von 60")).toBeInTheDocument();
    expect(firstShown()).toBe(firstOfPageOne);
  });

  it("shows the remainder on the last page and disables Weiter there", async () => {
    renderMany(syntheticManyFindings(120));
    const nav = within(navigation());
    await userEvent.click(nav.getByRole("button", { name: "Weiter" }));
    await userEvent.click(nav.getByRole("button", { name: "Weiter" }));
    expect(screen.getByText("Seite 3 von 3")).toBeInTheDocument();
    expect(screen.getAllByRole("article")).toHaveLength(20);
    expect(nav.getByRole("button", { name: "Weiter" })).toBeDisabled();
  });

  it("returns to page 1 when the severity filter changes", async () => {
    renderMany();
    await userEvent.click(within(navigation()).getByRole("button", { name: "Weiter" }));
    expect(screen.getByText("Seite 2 von 60")).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("Schwere"), "hoch");
    expect(screen.getByText("Seite 1 von 20")).toBeInTheDocument();
    expect(screen.getByText("1.000 von 3.000 Befunden")).toBeInTheDocument();
  });

  it("returns to page 1 for every other filter and when the filters are reset", async () => {
    renderMany(syntheticManyFindings(120));
    const next = () => userEvent.click(within(navigation()).getByRole("button", { name: "Weiter" }));
    await next();
    expect(screen.getByText("Seite 2 von 3")).toBeInTheDocument();
    // 72 of the 120 findings belong to title 02: two pages, again starting on page 1.
    await userEvent.selectOptions(screen.getByLabelText("Titel"), "02");
    expect(screen.getByText("Seite 1 von 2")).toBeInTheDocument();
    await next();
    await userEvent.selectOptions(screen.getByLabelText("Kategorie"), "Fehler");
    expect(screen.getByText("Seite 1 von 2")).toBeInTheDocument();
    await next();
    await userEvent.click(screen.getByRole("button", { name: "Filter zurücksetzen" }));
    expect(screen.getByText("Seite 1 von 3")).toBeInTheDocument();
    await next();
    await userEvent.selectOptions(screen.getByLabelText("Quelle"), "Regel");
    expect(screen.getByText("Seite 1 von 3")).toBeInTheDocument();
    await next();
    await userEvent.selectOptions(screen.getByLabelText("Bewertung"), "Offen");
    expect(screen.getByText("Seite 1 von 3")).toBeInTheDocument();
  }, 20_000);

  it("keeps the jump button working on a card of page 2", async () => {
    const { onJump } = renderMany();
    await userEvent.click(within(navigation()).getByRole("button", { name: "Weiter" }));
    const card = screen.getAllByRole("article")[0];
    const number = /Synthetische Begruendung (\d+)/.exec(card.textContent ?? "")![1];
    const index = Number(number) - 1;
    const expectedItem = syntheticResult.items[index % syntheticResult.items.length].id;
    await userEvent.click(
      within(card).getByRole("button", { name: /Position und Textstelle anzeigen/ }),
    );
    expect(onJump).toHaveBeenCalledWith(expectedItem, `Synthetischer Befund ${number}`);
  });

  it("shows no navigation for 50 or fewer findings", () => {
    renderMany(syntheticManyFindings(50));
    expect(screen.getAllByRole("article")).toHaveLength(50);
    expect(screen.queryByRole("navigation", { name: navigationName })).toBeNull();
    expect(screen.queryByText(/^Seite \d+ von \d+$/)).toBeNull();
  });

  it("shows no navigation for the five findings of the synthetic result", () => {
    renderPanel();
    expect(screen.queryByRole("navigation", { name: navigationName })).toBeNull();
  });

  it("shows 51 findings on two pages", async () => {
    renderMany(syntheticManyFindings(51));
    expect(screen.getByText("Seite 1 von 2")).toBeInTheDocument();
    await userEvent.click(within(navigation()).getByRole("button", { name: "Weiter" }));
    expect(screen.getAllByRole("article")).toHaveLength(1);
  });

  it("clamps the page when the list shrinks", async () => {
    const props = {
      nodes: syntheticResult.nodes,
      items: syntheticResult.items,
      reviews: {},
      onReview: vi.fn().mockResolvedValue(undefined),
      onJump: vi.fn(),
    };
    const { rerender } = render(<FindingsPanel findings={syntheticManyFindings(120)} {...props} />);
    await userEvent.click(within(navigation()).getByRole("button", { name: "Weiter" }));
    await userEvent.click(within(navigation()).getByRole("button", { name: "Weiter" }));
    expect(screen.getByText("Seite 3 von 3")).toBeInTheDocument();
    rerender(<FindingsPanel findings={syntheticManyFindings(60)} {...props} />);
    expect(screen.getByText("Seite 2 von 2")).toBeInTheDocument();
    expect(screen.getAllByRole("article")).toHaveLength(10);
    rerender(<FindingsPanel findings={syntheticManyFindings(5)} {...props} />);
    expect(screen.queryByRole("navigation", { name: navigationName })).toBeNull();
    expect(screen.getAllByRole("article")).toHaveLength(5);
  });
});
