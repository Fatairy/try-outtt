import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { PricingApiError } from "../pricing/api";
import { percentToFraction, PricingPanel, validateAssumptions } from "../pricing/PricingPanel";
import { syntheticEstimate } from "./pricingFixtures";

afterEach(() => window.localStorage.clear());

async function fillAndCalculate(values: { years?: string; escalation?: string; risk?: string; margin?: string }) {
  const user = userEvent.setup();
  const type = async (label: RegExp, value: string) => {
    const input = screen.getByLabelText(label);
    await user.clear(input);
    await user.type(input, value);
  };
  if (values.years !== undefined) await type(/Zeitraum bis zur Ausführung/, values.years);
  if (values.escalation !== undefined) await type(/jährlichen Preissteigerung/, values.escalation);
  if (values.risk !== undefined) await type(/Risikozuschlag/, values.risk);
  if (values.margin !== undefined) await type(/Gewinnmarge vom Netto-Angebot/, values.margin);
  await user.click(screen.getByRole("button", { name: /berechnen/ }));
  return user;
}

describe("percent conversion and validation", () => {
  it("converts German percent text to exact fraction strings", () => {
    expect(percentToFraction("3")).toBe("0.03");
    expect(percentToFraction("2,5")).toBe("0.025");
    expect(percentToFraction("10")).toBe("0.1");
    expect(percentToFraction("0")).toBe("0");
    expect(percentToFraction("14,1")).toBe("0.141");
    expect(percentToFraction("abc")).toBeNull();
  });

  it("rejects margin of 100 %, negative years, escalation of -100 % and empty company inputs", () => {
    const { errors, request } = validateAssumptions({
      futureYears: "-1",
      escalation: "-100",
      margin: "100",
      risk: "",
      overhead: "0",
      confirmCommonDate: false,
    });
    expect(request).toBeNull();
    expect(errors.futureYears).toMatch(/0 bis 50/);
    expect(errors.escalation).toMatch(/größer als −100/);
    expect(errors.margin).toMatch(/unter 100/);
    expect(errors.risk).toMatch(/Risikozuschlag/);
  });

  it("builds the API request with decimal-string fractions", () => {
    const { request } = validateAssumptions({ futureYears: "2", escalation: "3", margin: "10", risk: "5", overhead: "", confirmCommonDate: false });
    expect(request).toMatchObject({
      future_years: 2,
      annual_escalation: "0.03",
      company_margin: "0.1",
      risk_allowance: "0.05",
      overhead: "0",
    });
  });
});

describe("PricingPanel", () => {
  it("shows German validation messages and does not call the API", async () => {
    const create = vi.fn();
    render(<PricingPanel projectId="synthetic-project" create={create} load={vi.fn()} />);
    await fillAndCalculate({ years: "51", margin: "100", risk: "5" });
    expect(screen.getByText(/ganze Zahl von 0 bis 50/)).toBeInTheDocument();
    expect(screen.getByText(/unter 100 %/)).toBeInTheDocument();
    expect(create).not.toHaveBeenCalled();
  });

  it("shows three net scenarios, the partial-subtotal label, coverage and unresolved items", async () => {
    const create = vi.fn().mockResolvedValue(syntheticEstimate());
    render(<PricingPanel projectId="synthetic-project" create={create} load={vi.fn()} />);
    await fillAndCalculate({ years: "2", escalation: "3", risk: "5", margin: "10" });

    expect(create).toHaveBeenCalledWith(
      "synthetic-project",
      expect.objectContaining({ future_years: 2, annual_escalation: "0.03", company_margin: "0.1", risk_allowance: "0.05" }),
    );
    expect(await screen.findByText("Teilsumme")).toBeInTheDocument();
    expect(screen.getByText("Unterer Preis").parentElement).toHaveTextContent("1.704,40 €");
    expect(screen.getByText("Empfohlener Preis auf Medianbasis").parentElement).toHaveTextContent("1.951,90 €");
    expect(screen.getByText("Oberer Preis").parentElement).toHaveTextContent("2.323,20 €");
    expect(screen.getByText(/2 von 3 aktiven Positionen sind nicht/)).toBeInTheDocument();
    expect(screen.getByText("Abdeckung (Positionen)").parentElement).toHaveTextContent("33,3 %");

    const user = userEvent.setup();
    await user.selectOptions(screen.getByRole("combobox"), "unresolved");
    const rows = screen.getAllByRole("row");
    expect(rows.some((row) => within(row).queryByText("Synthetische Position A"))).toBe(false);
    expect(screen.getByText("Nur Marktvergleich")).toBeInTheDocument();
    expect(screen.getByText("Nicht bepreist")).toBeInTheDocument();
  });

  it("labels a complete total only when the API says so", async () => {
    const create = vi.fn().mockResolvedValue(syntheticEstimate({ total_kind: "complete_total" }));
    render(<PricingPanel projectId="synthetic-project" create={create} load={vi.fn()} />);
    await fillAndCalculate({ risk: "5", margin: "10" });
    expect(await screen.findByText("Vollständige Kalkulation")).toBeInTheDocument();
    expect(screen.queryByText("Teilsumme")).not.toBeInTheDocument();
  });

  it("separates material costs, bid prices and installed benchmarks and shows evidence in item details", async () => {
    const create = vi.fn().mockResolvedValue(syntheticEstimate());
    render(<PricingPanel projectId="synthetic-project" create={create} load={vi.fn()} />);
    const user = await fillAndCalculate({ risk: "5", margin: "10" });
    await screen.findByText("Teilsumme");

    const [firstDetails, secondDetails] = screen.getAllByRole("button", { name: /^Details zu OZ/ });
    await user.click(firstDetails);
    expect(screen.getByText("Materialkosten je Einheit (Einkauf)")).toBeInTheDocument();
    expect(screen.getByText(/Kalkulierter Angebots-EP/)).toBeInTheDocument();
    expect(screen.getByText(/3 Beobachtungen von 3 Anbietern/)).toBeInTheDocument();
    expect(screen.getByText("Synthetischer Lieferant 1")).toBeInTheDocument();
    expect(screen.getByText("2026-04-01")).toBeInTheDocument();
    expect(screen.getByText(/Sonstige direkte Kosten/)).toBeInTheDocument();

    await user.click(secondDetails);
    expect(screen.getByText(/Einbaupreis-Vergleich je Einheit/)).toBeInTheDocument();
    expect(screen.getByText("Kostenbasis für Angebotskalkulation fehlt")).toBeInTheDocument();
  });

  it("recalculates with changed assumptions into a new saved estimate", async () => {
    const create = vi
      .fn()
      .mockResolvedValueOnce(syntheticEstimate())
      .mockResolvedValueOnce(syntheticEstimate({ estimate_id: "est-synthetic-2", totals: { lower: "1", optimal: "2", upper: "3" } }));
    render(<PricingPanel projectId="synthetic-project" create={create} load={vi.fn()} />);
    await fillAndCalculate({ years: "2", risk: "5", margin: "10" });
    await screen.findByText("Teilsumme");
    await fillAndCalculate({ years: "5" });
    await waitFor(() => expect(create).toHaveBeenCalledTimes(2));
    expect(create.mock.calls[1][1]).toMatchObject({ future_years: 5 });
    expect(await screen.findByText("2,00 €")).toBeInTheDocument();
    expect(window.localStorage.getItem("mechatum.estimate.synthetic-project")).toBe("est-synthetic-2");
  });

  it("reloads the saved estimate and its assumptions unchanged", async () => {
    window.localStorage.setItem("mechatum.estimate.synthetic-project", "est-synthetic-1");
    const load = vi.fn().mockResolvedValue(syntheticEstimate());
    render(<PricingPanel projectId="synthetic-project" create={vi.fn()} load={load} />);
    expect(await screen.findByText("Teilsumme")).toBeInTheDocument();
    expect(load).toHaveBeenCalledWith("synthetic-project", "est-synthetic-1");
    expect(screen.getByLabelText(/Zeitraum bis zur Ausführung/)).toHaveValue("2");
    expect(screen.getByLabelText(/Gewinnmarge vom Netto-Angebot/)).toHaveValue("10");
    expect(screen.getByRole("button", { name: "Neu berechnen" })).toBeInTheDocument();
  });

  it("shows an honest notice instead of prices when the pricing service is not available", async () => {
    const create = vi.fn().mockRejectedValue(new PricingApiError("Der Preiskalkulations-Dienst ist nicht verfügbar.", true));
    render(<PricingPanel projectId="synthetic-project" create={create} load={vi.fn()} />);
    await fillAndCalculate({ risk: "5", margin: "10" });
    expect(await screen.findByText(/Dienst ist nicht verfügbar/)).toBeInTheDocument();
    expect(screen.queryByText("Unterer Preis")).not.toBeInTheDocument();
  });
});

describe("PricingPanel aggregates", () => {
  it("shows per-title totals and material-group evidence when the API provides them", async () => {
    const estimate = syntheticEstimate({
      titles: [
        { node_id: "t1", oz: "01", name: "Synthetischer Titel", totals: { lower: "1704.40", optimal: "1951.90", upper: "2323.20" }, priced_items: 1, unresolved_items: 2 },
      ],
      material_groups: [
        {
          key: "syn-beton", label: "Synthetischer Beton C25/30", unit: "m³", cost_basis: "material_supply",
          observation_count: 1, supplier_count: 1, prices: { lower: "100", optimal: "100", upper: "100" },
          evidence_level: "single", base_date: null, date_treatment: null,
        },
      ],
    });
    render(<PricingPanel projectId="synthetic-project" create={vi.fn().mockResolvedValue(estimate)} load={vi.fn()} />);
    await fillAndCalculate({ risk: "5", margin: "10" });
    expect(await screen.findByText("Summen je Titel (1)")).toBeInTheDocument();
    expect(screen.getByText("Synthetischer Titel")).toBeInTheDocument();
    expect(screen.getByText("Materialgruppen und Belege (1)")).toBeInTheDocument();
    expect(screen.getAllByText("Einzelwert").length).toBeGreaterThan(0);
    expect(screen.getByText("unbekannt")).toBeInTheDocument();
  });
});

describe("PricingPanel cost recipes", () => {
  it("saves a recipe with a confirmed single value and asks to recalculate", async () => {
    const materials = [
      {
        material_key: "syn|beton", label: "Synthetischer Beton", unit: "m3", price: "194.00",
        supplier: "Synthetischer Lieferant", effective_date: "2026-04-01", source_url: null, locator: null,
      },
    ];
    const storeRecipes = vi.fn(async (_projectId: string, recipes: unknown[]) => recipes as never);
    render(
      <PricingPanel
        projectId="synthetic-project"
        create={vi.fn().mockResolvedValue(syntheticEstimate())}
        load={vi.fn()}
        loadRecipes={vi.fn().mockResolvedValue([])}
        loadMaterials={vi.fn().mockResolvedValue(materials)}
        storeRecipes={storeRecipes}
      />,
    );
    const user = await fillAndCalculate({ risk: "5", margin: "10" });
    await screen.findByText("Teilsumme");
    await user.click(screen.getAllByRole("button", { name: /^Details zu OZ/ })[2]);
    await user.selectOptions(screen.getByLabelText("Material aus geprüften Quellen"), "syn|beton");
    await user.click(screen.getByLabelText(/Einzelwert als Festwert bestätigen/));
    await user.type(screen.getByLabelText(/^Lohn/), "20,50");
    await user.click(screen.getByRole("button", { name: "Kostenansatz speichern" }));

    expect(storeRecipes).toHaveBeenCalledWith("synthetic-project", [
      expect.objectContaining({
        item_id: "i3",
        materials: [
          { material_key: "syn|beton", unit: "m3", consumption: "1", waste: "0", confirm_point_price: true, confirm_terms: false },
        ],
        labour: "20.5",
        equipment: null,
        included_elsewhere: [],
      }),
    ]);
    expect(await screen.findByText(/Kostenansatz gespeichert/)).toBeInTheDocument();
  });

  it("rejects a malformed amount with a German message", async () => {
    render(
      <PricingPanel
        projectId="synthetic-project"
        create={vi.fn().mockResolvedValue(syntheticEstimate())}
        load={vi.fn()}
        loadRecipes={vi.fn().mockResolvedValue([])}
        loadMaterials={vi.fn().mockResolvedValue([])}
        storeRecipes={vi.fn()}
      />,
    );
    const user = await fillAndCalculate({ risk: "5", margin: "10" });
    await screen.findByText("Teilsumme");
    await user.click(screen.getAllByRole("button", { name: /^Details zu OZ/ })[2]);
    await user.type(screen.getByLabelText(/^Lohn/), "abc");
    await user.click(screen.getByRole("button", { name: "Kostenansatz speichern" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Zahl mit Komma");
  });
});

describe("PricingPanel comparison prices", () => {
  it("shows comparison prices separately and explains excluded same-project sources", async () => {
    const estimate = syntheticEstimate({
      benchmark_totals: { lower: "100", optimal: "125", upper: "150" },
      benchmark_coverage: { matched_items: 1, active_items: 3, source_projects: 2, pool_size: 381, total_kind: "partial_subtotal" },
      excluded_sources: [{ source_id: "SYN-PROJ", reason: "Gleiches Projekt", share: 0.66 }],
    });
    render(<PricingPanel projectId="synthetic-project" create={vi.fn().mockResolvedValue(estimate)} load={vi.fn()} />);
    await fillAndCalculate({ risk: "5", margin: "10" });
    expect(await screen.findByText("Vergleichspreise aus Vorprojekten (Einbaupreise, netto)")).toBeInTheDocument();
    expect(screen.getByText("1 von 3 Positionen")).toBeInTheDocument();
    expect(screen.getByText("Median aus Vorprojekten").parentElement).toHaveTextContent("125,00 €");
    expect(screen.getByText(/keine weitere\s+Marge/)).toBeInTheDocument();
    expect(screen.getByText(/SYN-PROJ – Gleiches Projekt \(66 % der Texte\)/)).toBeInTheDocument();
    // The bid result stays separate.
    expect(screen.getByText("Empfohlener Preis auf Medianbasis").parentElement).toHaveTextContent("1.951,90 €");
  });
});
