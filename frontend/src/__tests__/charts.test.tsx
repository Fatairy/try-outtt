import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Interval } from "../analysis/api";
import { NegotiationReplay, ZERO_STEPS_CAPTION } from "../analysis/charts/NegotiationReplay";
import { PriceBand } from "../analysis/charts/PriceBand";
import { RiskStrip } from "../analysis/charts/RiskStrip";

// SYNTHETIC test fixtures: invented values, not taken from any real BoQ, catalogue or run.
const SYNTHETIC_INTERVAL: Interval = {
  group_id: "synth-g1",
  low_ep: "90",
  high_ep: "120",
  fair_ep: "105",
  L: "60",
  H: "160",
  outcome: "holds",
  positions: {},
  holds: {
    seller: [{ lever_id: "material:0:anchor", evidence_ids: ["synth-ev1"], quote: null }],
    buyer: [{ lever_id: "manpower:rate", evidence_ids: ["synth-hr1"], quote: null }],
  },
  component_bounds: { material: ["40", "70"], manpower: ["30", "35"], logistics: ["5", "8"], inflation: ["0", "2"] },
  steps: [
    { step: 1, conceder: "seller", r_seller: "0.5", r_buyer: "0", moved: ["logistics:transport"], p_seller: "140", p_buyer: "60" },
    { step: 2, conceder: "buyer", r_seller: "0", r_buyer: "0.5", moved: ["inflation:g", "manpower:hours"], p_seller: "140", p_buyer: "90" },
  ],
  arguments: {},
};

function mockReducedMotion(matches: boolean) {
  vi.stubGlobal(
    "matchMedia",
    vi.fn((query: string) => ({
      matches: matches && query.includes("prefers-reduced-motion"),
      media: query,
      onchange: null,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      addListener: vi.fn(),
      removeListener: vi.fn(),
      dispatchEvent: vi.fn(),
    })),
  );
}

afterEach(() => vi.unstubAllGlobals());

const pct = (value: string | null) => Number((value ?? "").replace("%", ""));

describe("PriceBand (synthetic)", () => {
  it("places the fair marker between the low and high ends and labels in German euros", () => {
    render(<PriceBand label="SYNTHETISCH Band" low="100" fair="130" high="180" />);
    const fill = screen.getByTestId("price-band-fill");
    const start = pct(fill.getAttribute("x"));
    const end = start + pct(fill.getAttribute("width"));
    const fair = pct(screen.getByTestId("price-band-fair").getAttribute("cx"));
    expect(start).toBeLessThan(fair);
    expect(fair).toBeLessThan(end);
    expect(screen.getByText("130,00 €")).toBeInTheDocument();
    expect(screen.getByRole("img")).toHaveAccessibleName(/unten 100,00 €, fair 130,00 €, oben 180,00 €/);
  });

  it("draws no band and no zero value when a bound is unknown", () => {
    render(<PriceBand label="SYNTHETISCH Band" low={null} fair="130" high="180" />);
    expect(screen.queryByTestId("price-band-fill")).not.toBeInTheDocument();
    expect(screen.queryByTestId("price-band-fair")).not.toBeInTheDocument();
    expect(screen.getByText("Preisspanne unbekannt")).toBeInTheDocument();
    expect(screen.queryByText("0,00 €")).not.toBeInTheDocument();
  });
});

describe("NegotiationReplay (synthetic)", () => {
  it("advances with the step control and shows the holds in the final state", async () => {
    mockReducedMotion(false);
    const user = userEvent.setup();
    render(<NegotiationReplay interval={SYNTHETIC_INTERVAL} autoPlay={false} />);
    const status = screen.getByTestId("replay-status");
    expect(status).toHaveTextContent("Ausgangslage");
    expect(screen.queryByTestId("replay-holds")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Nächster Schritt" }));
    expect(status).toHaveTextContent("Schritt 1 von 2");
    expect(status).toHaveTextContent("Bieter gibt nach.");
    expect(within(status).getByText("Logistik (Transport)")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Nächster Schritt" }));
    expect(status).toHaveTextContent("Schritt 2 von 2");
    expect(within(status).getByText("Preissteigerung")).toBeInTheDocument();
    const holds = screen.getByTestId("replay-holds");
    expect(holds).toHaveTextContent("Bieter hält: Material 1 (Preis)");
    expect(holds).toHaveTextContent("Auftraggeber hält: Lohn (Stundensatz)");
    expect(holds).toHaveTextContent("Risiko-Spanne: 30,00 €");
    expect(screen.getByRole("button", { name: "Nächster Schritt" })).toBeDisabled();
  });

  it("shows the static band caption when there are no steps", () => {
    mockReducedMotion(false);
    render(<NegotiationReplay interval={{ ...SYNTHETIC_INTERVAL, steps: [] }} />);
    expect(screen.getByText(ZERO_STEPS_CAPTION)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Abspielen" })).not.toBeInTheDocument();
    expect(screen.getByTestId("replay-holds")).toBeInTheDocument();
  });

  it("jumps to the final state without autoplay under reduced motion", () => {
    mockReducedMotion(true);
    render(<NegotiationReplay interval={SYNTHETIC_INTERVAL} />);
    expect(screen.getByTestId("replay-status")).toHaveTextContent("Schritt 2 von 2");
    expect(screen.getByTestId("replay-holds")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Abspielen" })).toBeInTheDocument();
    expect(screen.getByRole("slider", { name: "Verhandlungsschritt" })).toHaveValue("2");
  });
});

describe("RiskStrip (synthetic)", () => {
  it("renders a hatched cell for an unknown score instead of 0", () => {
    render(
      <RiskStrip
        cells={[
          { id: "synth-a", oz: "01.01", score: 72 },
          { id: "synth-b", oz: "01.02", score: null },
        ]}
      />,
    );
    const cells = within(screen.getByRole("list", { name: "Risiko je Position" })).getAllByRole("listitem");
    expect(cells).toHaveLength(2);
    expect(cells[0]).not.toHaveClass("risk-cell--unknown");
    expect(cells[1]).toHaveClass("risk-cell--unknown");
    expect(cells[1]).toHaveAccessibleName("OZ 01.02: nicht bewertbar");
    expect(cells[1].getAttribute("style") ?? "").not.toContain("background");
  });
});
