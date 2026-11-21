import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { BoqExplorer } from "../components/BoqExplorer";
import { syntheticPdfResult, syntheticResult } from "./syntheticResult";

describe("BoqExplorer page numbers (PDF import)", () => {
  it("shows the source page of every item that has one", () => {
    render(
      <BoqExplorer
        nodes={syntheticPdfResult.nodes}
        items={syntheticPdfResult.items}
        focusItemId={null}
        focusQuote=""
      />,
    );
    const row = document.getElementById("position-02.0010") as HTMLElement;
    expect(within(row).getByText("Seite 3")).toBeInTheDocument();
    expect(screen.getAllByText(/^Seite \d+$/)).toHaveLength(syntheticPdfResult.items.length);
  });

  it("shows no page for items of other formats", () => {
    render(
      <BoqExplorer
        nodes={syntheticResult.nodes}
        items={syntheticResult.items}
        focusItemId={null}
        focusQuote=""
      />,
    );
    expect(screen.queryByText(/^Seite \d+$/)).toBeNull();
  });

  it("highlights the quote of a focused PDF item together with its page", () => {
    render(
      <BoqExplorer
        nodes={syntheticPdfResult.nodes}
        items={syntheticPdfResult.items}
        focusItemId="01.01.0010"
        focusQuote="Aushub Boden"
      />,
    );
    const row = document.getElementById("position-01.01.0010") as HTMLElement;
    expect(within(row).getByText("Seite 2")).toBeInTheDocument();
    expect(row.querySelector("mark")?.textContent).toBe("Aushub Boden");
  });
});
