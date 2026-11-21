import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ImportLogPanel } from "../components/ImportLogPanel";
import type { ImportLog } from "../types";
import { syntheticPdfResult, syntheticResult } from "./syntheticResult";

const UNCERTAIN_NOTE =
  "Aus PDF regelbasiert erkannt – Positionen, Mengen und Preise mit dem Original abgleichen.";

describe("ImportLogPanel for PDF imports", () => {
  it("shows page and line of an issue, or the page alone", () => {
    render(<ImportLogPanel log={syntheticPdfResult.project.import_log} remarks={[]} />);
    expect(screen.getByText("Seite 3, Zeile 12:")).toBeInTheDocument();
    expect(screen.getByText("Seite 5:")).toBeInTheDocument();
    expect(screen.getByText(/Synthetische nicht lesbare Zeile\./)).toBeInTheDocument();
  });

  it("marks an uncertain import with the badge 'unsicher' and the explaining sentence", () => {
    render(<ImportLogPanel log={syntheticPdfResult.project.import_log} remarks={[]} />);
    expect(screen.getByText("unsicher")).toBeInTheDocument();
    expect(screen.getByText(UNCERTAIN_NOTE)).toBeInTheDocument();
  });

  it("shows neither badge nor sentence for a certain import and keeps the line-only format", () => {
    const log: ImportLog = {
      ...syntheticResult.project.import_log,
      unreadable: [{ line: 7, item_number: "01.0010", message: "Synthetisch." }],
    };
    render(<ImportLogPanel log={log} remarks={[]} />);
    expect(screen.queryByText("unsicher")).toBeNull();
    expect(screen.queryByText(UNCERTAIN_NOTE)).toBeNull();
    expect(screen.getByText("Zeile 7:")).toBeInTheDocument();
    expect(screen.queryByText(/Seite/)).toBeNull();
  });
});
